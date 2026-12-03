"""Creatures of the North Pole card game: rules, binder economy, trading, packs and battles."""
import io
import json
import random

import pytest
from PIL import Image

from holiday_workshop.cards import binder, game
from holiday_workshop.cards.bosses import BOSSES, boss_card, boss_png
from holiday_workshop.cards.game import (HOUSES, PITY_PACKS, RATING_RANGE, active, fight_winner,
                                        parse_move, quiz_result, resolve_turn, roll_pack, seal_for, side,
                                        stats_for, validate_card)
from holiday_workshop.cards.sets import ABILITIES, LEGENDS, SET_SIZE
from holiday_workshop.workflows import card_pack, snowball_showdown
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages, pending_requests


def llm():
    return SchemaLlm(calls=[], answers={
        "PackHype": {"headline": "What a pull!", "lines": ["Nice."]},
        "RivalMove": {"move": "throw", "taunt": "Receipts, please."},
        "Commentary": {"line": "What a throw!"},
    })


# ---------------------------------------------------------------- rules


def test_set_list_is_complete_and_every_card_is_legal():
    assert SET_SIZE == 25 and len({L["no"] for L in LEGENDS.values()}) == 25
    for lid, L in LEGENDS.items():
        lo, hi = RATING_RANGE[L["rarity"]]
        assert lo <= L["rating"] <= hi, lid
        assert L["ability"] in ABILITIES and L["house"] in HOUSES
        assert validate_card(binder.mint_legend(lid)) is None
    assert LEGENDS["midnight"]["rarity"] == "Mythic"
    for b in BOSSES:
        assert validate_card(boss_card(b)) is None and boss_card(b).rarity == "Secret"


def test_stats_follow_rating_and_house_shape():
    tank, glass = stats_for(80, "Evergreen", 1), stats_for(80, "Ember", 1)
    assert tank["cheer"] > glass["cheer"] and glass["throw"] > tank["throw"]
    assert stats_for(80, "Tinsel", 1)["dash"] > tank["dash"]
    assert all(1 <= v <= 99 for v in stats_for(99, "Evergreen", 3).values())
    card = binder.mint_legend("pip")
    assert card.level == 1 and card.rating == LEGENDS["pip"]["rating"]
    levelled = card.model_copy(update={"xp": game.LEVEL_XP[2]})
    assert levelled.level == 3 and levelled.rating == card.rating + 4


def test_packs_are_five_cards_best_last_with_a_pity_timer():
    rnd = random.Random(1)
    for _ in range(200):
        slots = roll_pack(rnd, 0, list(BOSSES))
        assert len(slots) == 5
        ranks = [game.RARITIES.index(s["rarity"]) for s in slots]
        assert ranks == sorted(ranks)
        assert all(1 <= s["grade"] <= 10 for s in slots)
    forced = roll_pack(random.Random(2), PITY_PACKS - 1, list(BOSSES))
    assert forced[-1]["rarity"] in ("Legendary", "Mythic", "Secret")


def test_turns_are_deterministic_and_houses_matter():
    def fresh():
        you = side([binder.mint_legend("inferno", card_id="a"), binder.mint_legend("pip", card_id="b"),
                    binder.mint_legend("moss", card_id="c")])
        rival = side([binder.mint_legend("glacius", card_id="d"), binder.mint_legend("bauble", card_id="e"),
                      binder.mint_legend("yukon", card_id="f")])
        return {"you": you, "rival": rival, "turn": 1, "fight": 1}

    a, b = fresh(), fresh()
    la = resolve_turn(a, {"kind": "throw"}, {"kind": "throw"}, "seed")
    lb = resolve_turn(b, {"kind": "throw"}, {"kind": "throw"}, "seed")
    assert la == lb
    hit = next(e for e in la if e["kind"] == "hit" and e["who"] == "you")
    assert hit["super"]  # Ember melts Frost
    s = fresh()
    log = resolve_turn(s, {"kind": "switch", "to": 2}, {"kind": "throw"}, "x")
    assert log[0]["kind"] == "send" and "Moss" in log[0]["text"]
    assert any(e.get("target") == "Moss" for e in log)  # the switch happens before the throw
    s = fresh()
    s["you"]["active"], s["rival"]["active"] = 1, 1  # Pip (Deep Freeze) vs Bauble
    resolve_turn(s, {"kind": "ability"}, {"kind": "throw"}, "x")
    assert s["you"]["team"][1]["uses"] == 1
    assert parse_move("ability", s) == {"kind": "throw"}  # used up this fight
    assert parse_move("switch 1", s) == {"kind": "switch", "to": 0}
    assert parse_move("banana", s) is None and parse_move("forfeit", s) == {"kind": "forfeit"}
    for f in s["rival"]["team"]:
        f["ko"] = True
    assert fight_winner(s) == "you"


def test_quiz_scoring_is_fair():
    answers = {"q_snow_day": "ski the steepest run", "q_drink": "peppermint iced latte",
               "q_role": "closes the deal", "q_move": "one huge snowball", "q_spirit": "black cat"}
    r = quiz_result(answers, random.Random(5))
    assert r["house"] == "Frost" and r["ability"] == "blizzard" and r["spirit"] == "a sleek black cat"
    lo, hi = RATING_RANGE[r["rarity"]]
    assert lo <= r["rating"] <= hi + (10 if r["lucky"] else 0)
    rolls = [quiz_result(answers, random.Random(i))["rarity"] for i in range(400)]
    assert rolls.count("Mythic") < 40 and "Secret" not in rolls


def test_card_files_round_trip_and_tampering_is_caught():
    card = binder.mint_legend("aurora", variant="holo", grade=7)
    png = binder.embed(binder.print_card(card), card)
    got, art = binder.read_card_file(png)
    assert got == card and art is None
    forged = card.model_copy(update={"base_rating": 99})
    with pytest.raises(ValueError, match="stats don't match"):
        binder.read_card_file(binder.embed(png, forged))
    custom = binder.mint(card_id="c1", name="Me", house="Ember", rarity="Common", base_rating=58,
                         ability="pounce", art="custom:c1")
    inflated = custom.model_copy(update={"base_rating": 90})
    inflated = inflated.model_copy(update={"seal": seal_for(inflated)})
    with pytest.raises(ValueError, match="off the chart"):
        binder.read_card_file(binder.embed(png, inflated))
    plain = io.BytesIO()
    Image.new("RGB", (10, 10)).save(plain, format="PNG")
    with pytest.raises(ValueError, match="no card data"):
        binder.read_card_file(plain.getvalue())


# ---------------------------------------------------------------- binder economy


def test_tickets_snowflakes_merge_melt_and_polish():
    data = binder.load()
    assert data["tickets"] == game.WELCOME_TICKETS
    assert binder.claim_daily() == game.WELCOME_TICKETS + 1
    with pytest.raises(binder.GameError, match="already claimed"):
        binder.claim_daily()
    a = binder.add_card(binder.mint_legend("blitz", grade=5))
    b = binder.add_card(binder.mint_legend("blitz", variant="gold", grade=8))
    c = binder.add_card(binder.mint_legend("blitz"))
    assert [x.card_id for x in binder.duplicates_of(a)] and binder.summary()["set_owned"] == 1
    merged = binder.merge(a.card_id, b.card_id)
    assert merged.level == 2 and merged.variant == "gold" and merged.grade == 8
    assert binder.get_card(b.card_id) is None
    snow = binder.melt(c.card_id)
    assert snow == game.MELT["Rare"] and binder.load()["snow"] == snow
    with pytest.raises(binder.GameError, match="snowflakes"):
        binder.buy_ticket()
    with pytest.raises(binder.GameError, match="Mint 9|costs"):
        binder.polish(merged.card_id)  # 8 -> 9 costs 135, we have 15
    d = binder.load()
    d["snow"] = 500
    binder.save(d)
    assert binder.polish(merged.card_id).grade == 9
    assert binder.buy_ticket() == game.WELCOME_TICKETS + 2
    s = binder.summary()
    assert s["score"] > 0 and s["rank"] == "Snowflake" and len(s["slots"]) == SET_SIZE + len(BOSSES)


def test_trading_a_card_into_another_binder(tmp_path, monkeypatch):
    card = binder.add_card(binder.mint_legend("starla", variant="prism", grade=9))
    sent = binder.trade_out(card.card_id)
    assert binder.get_card(card.card_id) is None and binder.load()["snow"] == 5
    monkeypatch.setenv("FESTIVE_OUTPUT_DIR", str(tmp_path / "coworker"))
    binder.set_collector("Robin")
    got, had, bonus = binder.import_card(sent)
    assert not had and bonus and got.card_id == card.card_id and got.owners[-1] == "Robin"
    assert binder.load()["tickets"] == game.WELCOME_TICKETS + 1  # first trade of the day
    _, had, bonus = binder.import_card(sent)
    assert had and not bonus


def test_completing_a_house_pays_out():
    for lid, L in LEGENDS.items():
        if L["house"] == "Frost":
            binder.add_card(binder.mint_legend(lid))
    data = binder.load()
    assert "Frost" in data["houses_done"] and data["tickets"] == game.WELCOME_TICKETS + 2


# ---------------------------------------------------------------- Card Pack workflow


async def test_pack_spends_a_ticket_and_prints_five_cards_for_free():
    svc = install_services()
    fake = llm()
    h = Harness(card_pack.build(model_for=lambda role: fake))
    events = await h.start(json.dumps({"collector": "Kelby"}))
    result = final_output(events)
    assert result and result["artwork"]["filename"] == "pack.gif"
    assert len(result["extra_artifacts"]) == 5
    painted = result["image_operations_used"]
    assert len(svc.images.calls) == painted <= 1
    s = binder.summary()
    assert len(s["cards"]) == 5 and s["collector"] == "Kelby" and s["packs_opened"] == 1
    assert s["tickets"] == game.WELCOME_TICKETS - 1
    assert fake.calls == ["PackHype"]
    for c in s["cards"]:
        assert binder.read_card_file(binder.card_file(c["card_id"]).read_bytes())[0].card_id == c["card_id"]


async def test_alt_art_pull_paints_one_image(monkeypatch):
    svc = install_services()
    monkeypatch.setattr(game, "ALT_ART_CHANCE", 1.0)
    d = binder.load()
    d["packs_since_hit"] = PITY_PACKS - 1  # pity: the last card is Legendary or better
    binder.save(d)
    h = Harness(card_pack.build(model_for=lambda role: llm()))
    events = await h.start("{}")
    assert final_output(events)["image_operations_used"] >= 1
    alts = [c for c in binder.summary()["cards"] if c["variant"] == "alt_art"]
    assert alts and len(svc.images.calls) == len(alts)
    assert binder.art_file(alts[0]["card_id"]).exists()
    # The painted art travels inside the card file.
    _, art = binder.read_card_file(binder.card_file(alts[0]["card_id"]).read_bytes())
    assert art and binder.load()["packs_since_hit"] == 0


async def test_no_tickets_no_pack():
    svc = install_services()
    d = binder.load()
    d["tickets"] = 0
    binder.save(d)
    h = Harness(card_pack.build(model_for=lambda role: llm()))
    events = await h.start("{}")
    assert final_output(events) is None and svc.images.calls == []
    assert any("No pack tickets" in m for m in messages(events))


# ---------------------------------------------------------------- Snowball Showdown workflow


async def play(h, start: str, move="throw", gift="1", limit=200):
    events = await h.start(start)
    for _ in range(limit):
        reqs = pending_requests(events)
        if not reqs or final_output(events):
            return events
        iid, inv, args = reqs[-1]
        events = await h.resume(iid, inv, {"result": gift if iid.startswith("sd_gift") else move})
    raise AssertionError("match never ended")


async def test_friendly_with_an_empty_binder_borrows_starters():
    svc = install_services()
    fake = llm()
    h = Harness(snowball_showdown.build(model_for=lambda role: fake))
    events = await h.start('{"opponent": "random"}')
    [(iid, inv, args)] = pending_requests(events)
    board = args["payload"]
    assert len(board["you"]["team"]) == 3 and len(board["rival"]["team"]) == 3
    assert {"kind": "throw"} in board["moves"]
    assert any("Borrowing 3" in m for m in messages(events))
    events = await play(h, '{"opponent": "random"}')
    assert final_output(events)["artwork"]["filename"] == "showdown.gif"
    assert svc.images.calls == []  # battles never paint
    assert "RivalMove" in fake.calls and fake.calls.count("Commentary") == 1
    assert len(binder.load()["battles"]) == 1


async def test_your_cards_earn_xp_and_a_bad_move_is_asked_again():
    install_services()
    for lid in ("midnight", "juniper", "inferno"):
        binder.add_card(binder.mint_legend(lid))
    h = Harness(snowball_showdown.build(model_for=lambda role: llm()))
    events = await h.start('{"opponent": "the_yeti"}')
    [(iid, inv, _)] = pending_requests(events)
    events = await h.resume(iid, inv, {"result": "banana"})
    [(iid2, inv2, _)] = pending_requests(events)
    assert iid2 != iid
    events = await h.resume(iid2, inv2, {"result": "forfeit"})
    assert final_output(events)  # a forfeit still wraps up (and counts as a loss)
    log = binder.load()["battles"]
    assert len(log) == 1 and not log[0]["won"]
    assert all(c.xp == game.XP_LOSS for c in binder.all_cards())


async def test_gauntlet_gifts_and_boss_cards(monkeypatch):
    install_services()
    for lid in ("midnight", "juniper", "inferno"):
        binder.add_card(binder.mint_legend(lid))
    weak = lambda b: [binder.mint_legend("pinecone", card_id=f"{b}-{i}") for i in range(3)]  # noqa: E731
    monkeypatch.setattr(snowball_showdown, "_boss_team", weak)
    h = Harness(snowball_showdown.build(model_for=lambda role: llm()))
    events = await play(h, '{"mode": "gauntlet"}')
    assert final_output(events)
    data = binder.load()
    assert set(data["bosses_beaten"]) == set(BOSSES) and data["gauntlet_best"] == 4
    assert "North Pole Champion" in data["badges"]
    owned = {c.legend_id for c in binder.all_cards()}
    assert {f"boss-{b}" for b in BOSSES} <= owned
    assert data["tickets"] >= game.WELCOME_TICKETS + 4


async def test_unknown_opponent_is_refused():
    install_services()
    h = Harness(snowball_showdown.build(model_for=lambda role: llm()))
    events = await h.start('{"opponent": "nobody"}')
    assert final_output(events) is None and not pending_requests(events)
    assert any("Unknown opponent" in m for m in messages(events))


# ---------------------------------------------------------------- the page and its API


def test_card_game_page_and_api():
    from fastapi.testclient import TestClient

    from holiday_workshop.web.server import create_app

    install_services()
    with TestClient(create_app(model_for=lambda role: llm())) as c:
        assert "Creatures of the North Pole" in c.get("/cards.html").text
        b = c.get("/api/cards/binder").json()
        assert b["tickets"] == game.WELCOME_TICKETS and len(b["slots"]) == SET_SIZE + len(BOSSES)
        assert len(c.get("/api/cards/set").json()["cards"]) == SET_SIZE + len(BOSSES)
        rules = c.get("/api/cards/rules").json()
        assert rules["pity_packs"] == PITY_PACKS and len(rules["quiz"]) == 5
        assert c.post("/api/cards/daily").status_code == 200
        assert c.post("/api/cards/daily").status_code == 422
        assert c.post("/api/cards/buy-ticket").status_code == 422
        assert {x["boss_id"] for x in c.get("/api/cards/bosses").json()["bosses"]} == set(BOSSES)
        assert c.get("/api/cards/bosses/krampus.png").headers["content-type"] == "image/png"
        assert c.get("/api/cards/legend/midnight.png").headers["content-type"] == "image/png"
        assert c.get("/api/cards/legend/midnight/art.jpg").status_code == 200
        assert c.get("/api/cards/back.png").status_code == 200
        assert c.get("/api/cards/fonts/Anton-Regular.ttf").status_code == 200
        assert c.get("/api/cards/fonts/..%2Fsettings.py").status_code == 404
        card = boss_card("befana", card_id="gift-1")
        traded = binder.embed(boss_png("befana"), card)
        r = c.post("/api/cards/import", files={"file": ("befana.png", traded, "image/png")})
        assert r.status_code == 200 and r.json()["card"]["name"] == "Befana" and r.json()["friendship_ticket"]
        assert c.get("/api/cards/card/gift-1/png?download=1").headers["content-disposition"].startswith("attachment")
        assert c.get("/api/cards/card/gift-1/holo").headers["content-type"] == "image/gif"
        bad = c.post("/api/cards/import", files={"file": ("x.png", boss_png("befana"), "image/png")})
        assert bad.status_code == 422
        for _ in range(2):
            binder.add_card(binder.mint_legend("waddles"))
        r = c.post("/api/cards/melt-duplicates").json()
        assert r["melted"] == 1 and r["snow"] == game.MELT["Common"]
        assert c.post("/api/cards/showcase", json={"ids": ["gift-1"]}).json()["showcase"] == ["gift-1"]
        assert c.get("/api/cards/poster.png").headers["content-type"] == "image/png"
        t = c.post("/api/cards/card/gift-1/trade")
        assert t.status_code == 200 and binder.get_card("gift-1") is None
