"""Holiday Legends card game: rules, binder and trading, Card Pack and Snowball Showdown."""
import io
import json

import pytest
from PIL import Image

from forever_festive.cards import binder
from forever_festive.cards.bosses import BOSSES, boss_card, boss_png
from forever_festive.cards.game import (RARITY_BUDGET, STATS, balance_stats, house_for,
                                        normalise_stat, resolve_round, seal_for, validate_card)
from forever_festive.workflows import card_pack, snowball_showdown
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages, pending_requests

SLOT = {"appearance": "A sprinter in a red track suit and a knitted hat.",
        "signature_move": "The Pivot Pirouette", "card_title": "The Sprinting Statistician",
        "origin_story": "Born in a spreadsheet. Raised on cocoa.", "catchphrase": "Data moves fast!",
        "special_ability": "Instant forecast", "festive_spirit": 90, "sleigh_speed": 99,
        "gift_wrapping": 80, "snowball_aim": 70}


def pack_llm():
    return SchemaLlm(calls=[], answers={"PackScript": {"cards": [SLOT] * 3}})


def duel_llm():
    return SchemaLlm(calls=[], answers={
        "RivalCall": {"stat": "sleigh speed", "use_special": True, "taunt": "Receipts, please."},
        "Commentary": {"line": "What a throw!"},
    })


# ---------------------------------------------------------------- rules


@pytest.mark.parametrize("rarity", list(RARITY_BUDGET))
def test_stats_hit_the_rarity_budget_and_keep_their_shape(rarity):
    s = balance_stats({"festive_spirit": 20, "sleigh_speed": 99, "gift_wrapping": 50, "snowball_aim": 50},
                      rarity, "Ember", "seed")
    assert sum(s.values()) == RARITY_BUDGET[rarity]
    assert max(s, key=s.get) == "sleigh_speed"
    assert all(15 <= v <= 99 for v in s.values())


def test_houses_and_stat_aliases():
    assert house_for("Spreadsheet Elf") == "Frost"
    assert house_for("a made-up archetype") in {"Frost", "Ember", "Tinsel", "Evergreen"}
    assert normalise_stat("Snowball aim") == "snowball_aim"
    assert normalise_stat("speed") == "sleigh_speed"
    assert normalise_stat("banana") is None


def test_rounds_are_deterministic_and_house_edge_applies():
    krampus, frost = boss_card("krampus"), boss_card("jack_frost")  # Ember melts Frost
    a = resolve_round(1, "you", "snowball_aim", krampus, frost, False, False, "s")
    b = resolve_round(1, "you", "snowball_aim", krampus, frost, False, False, "s")
    assert a == b and a.you_edge == 8 and a.rival_edge == 0


def test_card_files_round_trip_and_tampering_is_caught():
    card = boss_card("befana")
    png = binder.embed(boss_png("befana"), card)
    assert binder.read_card_file(png) == card
    forged = card.model_copy(update={"stats": {s: 99 for s in STATS}})
    with pytest.raises(ValueError, match="too strong|seal"):
        binder.read_card_file(binder.embed(boss_png("befana"), forged))
    plain = io.BytesIO()
    Image.new("RGB", (10, 10)).save(plain, format="PNG")
    with pytest.raises(ValueError, match="no card data"):
        binder.read_card_file(plain.getvalue())
    assert validate_card(card) is None and card.seal == seal_for(card)


# ---------------------------------------------------------------- Card Pack


async def test_daily_pack_makes_three_cards_into_the_binder_once_a_day():
    svc = install_services()
    llm = pack_llm()
    h = Harness(card_pack.build(model_for=lambda role: llm))
    events = await h.start(json.dumps({"pack": "daily", "collector": "Kelby"}))
    result = final_output(events)
    assert result and result["artwork"]["filename"] == "pack.gif"
    assert llm.calls == ["PackScript"]  # one text call for the whole pack
    assert len(svc.images.calls) == 3
    summary = binder.summary()
    assert len(summary["cards"]) == 3 and summary["collector"] == "Kelby"
    assert any(c["rarity"] != "Common" for c in summary["cards"])  # third slot is Rare+
    for c in summary["cards"]:
        assert sum(c["stats"].values()) == RARITY_BUDGET[c["rarity"]]
        assert binder.read_card_file(binder.card_file(c["card_id"]).read_bytes()).card_id == c["card_id"]
        assert binder.card_file(c["card_id"], "reveal").exists()
    # Same day again: refused before anything is spent.
    h2 = Harness(card_pack.build(model_for=lambda role: llm))
    events = await h2.start('{"pack": "daily"}')
    assert final_output(events) is None and len(svc.images.calls) == 3
    assert any("already open" in m for m in messages(events))


async def test_trading_a_card_into_another_binder(tmp_path, monkeypatch):
    install_services()
    h = Harness(card_pack.build(model_for=lambda role: pack_llm()))
    await h.start('{"pack": "booster"}')
    card = binder.summary()["cards"][0]
    sent = binder.card_file(card["card_id"]).read_bytes()
    monkeypatch.setenv("FESTIVE_OUTPUT_DIR", str(tmp_path / "coworker"))
    binder.set_collector("Robin")
    got, had = binder.import_card(sent)
    assert not had and got.card_id == card["card_id"] and got.owners[-1] == "Robin"
    assert binder.summary()["cards"][0]["source"] == "trade"


# ---------------------------------------------------------------- Snowball Showdown


async def play(h, first="aim special", third="wrapping"):
    events = await h.start('{"opponent": "krampus"}')
    [(iid, inv, args)] = pending_requests(events)
    assert args["payload"]["round"] == 1
    events = await h.resume(iid, inv, {"result": first})
    while (reqs := pending_requests(events)) and not final_output(events):
        iid, inv, args = reqs[-1]
        events = await h.resume(iid, inv, {"result": third})
    return events


async def test_showdown_loops_rounds_with_you_and_the_rival_calling():
    svc = install_services()
    llm = duel_llm()
    h = Harness(snowball_showdown.build(model_for=lambda role: llm))
    events = await play(h)
    result = final_output(events)
    assert result and result["artwork"]["filename"] == "showdown.gif"
    assert svc.images.calls == []  # battles never spend image credits
    rounds = (await h.sessions.get_session(app_name=h.app.name, user_id=h.user_id,
                                           session_id=h.session_id)).state["sd_rounds"]
    assert 2 <= len(rounds) <= 3
    assert rounds[0]["caller"] == "you" and rounds[0]["you_special"] and rounds[0]["stat"] == "snowball_aim"
    assert rounds[1]["caller"] == "rival" and rounds[1]["stat"] == "sleigh_speed"
    assert "RivalCall" in llm.calls and llm.calls.count("Commentary") == len(rounds)
    log = binder.load()["battles"]
    assert len(log) == 1 and log[0]["boss"] == "krampus"


async def test_bad_stat_is_asked_again_and_forfeit_ends_free():
    install_services()
    h = Harness(snowball_showdown.build(model_for=lambda role: duel_llm()))
    events = await h.start('{"opponent": "the_yeti"}')
    [(iid, inv, _)] = pending_requests(events)
    events = await h.resume(iid, inv, {"result": "banana"})
    [(iid2, inv2, _)] = pending_requests(events)
    assert iid2 != iid
    events = await h.resume(iid2, inv2, {"result": "forfeit"})
    assert final_output(events) is None and binder.load()["battles"] == []


async def test_unknown_opponent_is_refused():
    install_services()
    h = Harness(snowball_showdown.build(model_for=lambda role: duel_llm()))
    events = await h.start('{"opponent": "nobody"}')
    assert final_output(events) is None and not pending_requests(events)
    assert any("Unknown opponent" in m for m in messages(events))


def test_every_boss_is_a_legal_card():
    for b in BOSSES:
        assert validate_card(boss_card(b)) is None


def test_card_game_page_and_api():
    from fastapi.testclient import TestClient

    from forever_festive.web.server import create_app

    install_services()
    with TestClient(create_app(model_for=lambda role: duel_llm())) as c:
        assert "Holiday Legends" in c.get("/cards.html").text
        assert c.get("/api/cards/binder").json()["set_progress"]["total"] == 12
        bosses = c.get("/api/cards/bosses").json()["bosses"]
        assert {b["boss_id"] for b in bosses} == set(BOSSES)
        assert c.get("/api/cards/bosses/krampus.png").headers["content-type"] == "image/png"
        assert c.get("/api/cards/back.png").status_code == 200
        assert c.get("/api/cards/fonts/Anton-Regular.ttf").status_code == 200
        assert c.get("/api/cards/fonts/..%2Fsettings.py").status_code == 404
        traded = binder.embed(boss_png("befana"), boss_card("befana"))
        r = c.post("/api/cards/import", files={"file": ("befana.png", traded, "image/png")})
        assert r.status_code == 200 and r.json()["card"]["name"] == "Befana"
        assert c.get("/api/cards/card/boss-befana/png?download=1").headers["content-disposition"].startswith("attachment")
        bad = c.post("/api/cards/import", files={"file": ("x.png", boss_png("befana"), "image/png")})
        assert bad.status_code == 422
