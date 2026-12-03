"""Your binder: the local collection and the game's economy. No server, all on your machine.

<output dir>/binder/
    collection.json     collector, cards, tickets, snowflakes, pity counter, battles, badges
    cards/<id>.png      the printed card, with its CardRecord embedded (the PNG *is* the trade file)
    art/<id>.jpg        painted art for Alt Art and custom cards (set cards share committed art)

Economy in one breath: packs cost 1 ticket. You get 3 welcome tickets, 1 free ticket a day,
1 per Showdown win (3 a day), 1 per boss in a Gauntlet run, 1 for your first trade-in each day
and 2 for finishing a house. Duplicates can be merged (XP; the better finish and grade survive),
melted into snowflakes, or traded. 100 snowflakes buy a ticket; snowflakes also polish a card's
condition up a grade (up to 9: Gem Mint only comes out of a pack).
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import re
import threading
import uuid
from pathlib import Path

from PIL import Image, PngImagePlugin

from ..outputs import output_root
from . import game
from .game import (HOUSE_BONUS, LEVEL_XP, SET_BONUS, SNOW_PER_TICKET, WELCOME_TICKETS,
                   WIN_TICKETS_PER_DAY, XP_LOSS, XP_MERGE, XP_WIN, CardRecord, card_score, melt_value,
                   polish_cost, rank_for, seal_for, validate_card)
from .sets import LEGENDS, SET_SIZE

CHUNK = "puma-north-pole-card"
ART_CHUNK = "puma-north-pole-art"
_LOCK = threading.RLock()


class GameError(ValueError):
    """A friendly reason an action can't happen (shown to the person as is)."""


def root() -> Path:
    return output_root() / "binder"


def _path() -> Path:
    return root() / "collection.json"


def _empty() -> dict:
    return {"version": 2, "collector": "", "cards": {}, "tickets": WELCOME_TICKETS, "snow": 0,
            "packs_opened": 0, "packs_since_hit": 0, "battles": [], "badges": [], "daily": "",
            "wins": {}, "friend": "", "houses_done": [], "showcase": [], "bosses_beaten": [],
            "gauntlet_best": 0}


def load() -> dict:
    with _LOCK:
        try:
            data = json.loads(_path().read_text())
        except (OSError, ValueError):
            data = _empty()
            _migrate_series_1(data)
        return {**_empty(), **data}


def save(data: dict) -> None:
    with _LOCK:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
        tmp.replace(p)


def today() -> str:
    return dt.date.today().isoformat()


def collector() -> str:
    return load().get("collector") or "You"


def set_collector(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()[:30]
    with _LOCK:
        data = load()
        data["collector"] = name
        save(data)
    return name


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def mint(**fields) -> CardRecord:
    fields.setdefault("minted_at", dt.datetime.now().isoformat(timespec="seconds"))
    fields.setdefault("minted_by", collector())
    card = CardRecord(**fields)
    return card.model_copy(update={"seal": seal_for(card)})


def mint_legend(legend_id: str, *, variant: str = "normal", grade: int = 8, card_id: str | None = None) -> CardRecord:
    if legend_id.startswith("boss-"):
        from .bosses import boss_card

        c = boss_card(legend_id[5:], card_id=card_id or new_id(), variant=variant, grade=grade)
        c = c.model_copy(update={"minted_by": collector(), "minted_at": dt.datetime.now().isoformat(timespec="seconds"),
                                 "art": f"alt:{c.card_id}" if variant == "alt_art" else c.art})
        return c.model_copy(update={"seal": seal_for(c)})
    L = LEGENDS[legend_id]
    cid = card_id or new_id()
    return mint(card_id=cid, legend_id=legend_id, no=L["no"], name=L["name"], species=L["species"],
                house=L["house"], rarity=L["rarity"], base_rating=L["rating"], variant=variant,
                grade=grade, ability=L["ability"], flavour=L["flavour"],
                art=f"alt:{cid}" if variant == "alt_art" else f"legend:{legend_id}")


# ---------------------------------------------------------------- art and card files


def art_file(card_id: str) -> Path:
    return root() / "art" / f"{card_id}.jpg"


def card_file(card_id: str) -> Path:
    return root() / "cards" / f"{card_id}.png"


def art_for(card: CardRecord) -> bytes:
    kind, _, ref = card.art.partition(":")
    if kind in ("alt", "custom"):
        f = art_file(ref)
        if f.exists():
            return f.read_bytes()
        from ..render import placeholder_art

        return placeholder_art(card.name)
    from .art import base_art

    return base_art(card.art)


def save_art(card_id: str, data: bytes) -> None:
    f = art_file(card_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((900, 1125))
    img.save(f, format="JPEG", quality=86)


def embed(png: bytes, card: CardRecord) -> bytes:
    """Write the CardRecord (and painted art, for one-of-a-kind cards) into the PNG."""
    img = Image.open(io.BytesIO(png))
    info = PngImagePlugin.PngInfo()
    info.add_itxt(CHUNK, card.model_dump_json())
    if card.art.startswith(("alt:", "custom:")) and art_file(card.card_id).exists():
        info.add_text(ART_CHUNK, base64.b64encode(art_file(card.card_id).read_bytes()).decode())
    out = io.BytesIO()
    img.save(out, format="PNG", pnginfo=info, compress_level=4)
    return out.getvalue()


def print_card(card: CardRecord) -> bytes:
    """Render the card face from its art and save the trade file. Free: no model calls."""
    from .fx import render_record

    png = embed(render_record(art_for(card), card), card)
    f = card_file(card.card_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(png)
    return png


def read_card_file(data: bytes) -> tuple[CardRecord, bytes | None]:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        text = {**(getattr(img, "text", None) or {}), **img.info}
        raw = text.get(CHUNK)
    except Exception as e:  # noqa: BLE001
        raise GameError("That file isn't a card image.") from e
    if not raw:
        raise GameError("That image isn't a Holiday Legends card file (no card data inside). "
                        "Send the card PNG from the binder, not a screenshot.")
    try:
        card = CardRecord.model_validate_json(raw)
    except ValueError as e:
        raise GameError("That card is from Series 1 or is damaged. Series 2 card files only.") from e
    problem = validate_card(card)
    if problem:
        raise GameError(f"Krampus confiscated that card: {problem}.")
    art = text.get(ART_CHUNK)
    return card, (base64.b64decode(art) if art else None)


# ---------------------------------------------------------------- collection


def _entry(card: CardRecord, source: str, data: dict) -> dict:
    old = data["cards"].get(card.card_id, {})
    return {**card.model_dump(), "source": old.get("source", source),
            "added_at": old.get("added_at", dt.datetime.now().isoformat(timespec="seconds")),
            "wins": old.get("wins", 0), "losses": old.get("losses", 0)}


def add_card(card: CardRecord, *, source: str = "pack", art: bytes | None = None) -> CardRecord:
    with _LOCK:
        if art is not None:
            save_art(card.card_id, art)
        data = load()
        me = collector()
        owners = list(card.owners)
        if not owners or owners[-1] != me:
            owners.append(me)
        card = card.model_copy(update={"owners": owners[-8:]})
        print_card(card)
        data["cards"][card.card_id] = _entry(card, source, data)
        _check_houses(data)
        save(data)
        return card


def get_card(card_id: str) -> CardRecord | None:
    entry = load()["cards"].get(card_id)
    if not entry:
        return None
    return CardRecord.model_validate({k: v for k, v in entry.items() if k in CardRecord.model_fields})


def all_cards() -> list[CardRecord]:
    return [CardRecord.model_validate({k: v for k, v in e.items() if k in CardRecord.model_fields})
            for e in load()["cards"].values()]


def _update(card: CardRecord) -> CardRecord:
    """Re-seal, reprint and store a changed card."""
    card = card.model_copy(update={"seal": seal_for(card)})
    print_card(card)
    data = load()
    data["cards"][card.card_id] = _entry(card, "pack", data)
    save(data)
    return card


def remove_card(card_id: str) -> bool:
    with _LOCK:
        data = load()
        if data["cards"].pop(card_id, None) is None:
            return False
        data["showcase"] = [c for c in data["showcase"] if c != card_id]
        save(data)
    card_file(card_id).unlink(missing_ok=True)
    art_file(card_id).unlink(missing_ok=True)
    return True


def duplicates_of(card: CardRecord) -> list[CardRecord]:
    if card.legend_id == "custom":
        return []
    return [c for c in all_cards() if c.legend_id == card.legend_id and c.card_id != card.card_id]


# ---------------------------------------------------------------- tickets, snowflakes, pity


def claim_daily() -> int:
    with _LOCK:
        data = load()
        if data["daily"] == today():
            raise GameError("You already claimed today's free ticket. Come back tomorrow!")
        data["daily"] = today()
        data["tickets"] += 1
        save(data)
        return data["tickets"]


def spend_ticket() -> dict:
    with _LOCK:
        data = load()
        if data["tickets"] < 1:
            raise GameError("No pack tickets left. Claim your daily ticket, win a Showdown, run the "
                            "Gauntlet, or melt duplicates into snowflakes (100 = 1 ticket).")
        data["tickets"] -= 1
        save(data)
        return data


def refund_ticket() -> None:
    with _LOCK:
        data = load()
        data["tickets"] += 1
        save(data)


def note_pack(slots: list[dict]) -> None:
    with _LOCK:
        data = load()
        data["packs_opened"] += 1
        hit = any(s["rarity"] in ("Legendary", "Mythic", "Secret") for s in slots)
        data["packs_since_hit"] = 0 if hit else data["packs_since_hit"] + 1
        save(data)


def buy_ticket() -> int:
    with _LOCK:
        data = load()
        if data["snow"] < SNOW_PER_TICKET:
            raise GameError(f"A ticket costs {SNOW_PER_TICKET} snowflakes; you have {data['snow']}.")
        data["snow"] -= SNOW_PER_TICKET
        data["tickets"] += 1
        save(data)
        return data["tickets"]


def _grant(data: dict, tickets: int = 0, snow: int = 0) -> None:
    data["tickets"] += tickets
    data["snow"] += snow


def _check_houses(data: dict) -> list[str]:
    done = []
    for house in game.HOUSES:
        need = {k for k, v in LEGENDS.items() if v["house"] == house and v["rarity"] != "Mythic"}
        have = {c["legend_id"] for c in data["cards"].values()}
        if need <= have and house not in data["houses_done"]:
            data["houses_done"].append(house)
            _grant(data, tickets=2)
            data["badges"].append(f"{house} House complete")
            done.append(house)
    return done


# ---------------------------------------------------------------- duplicates


def merge(target_id: str, fodder_id: str) -> CardRecord:
    """Feed a duplicate into a card: +60 XP; the better finish and the better grade survive."""
    with _LOCK:
        t, f = get_card(target_id), get_card(fodder_id)
        if not t or not f:
            raise GameError("Both cards need to be in your binder.")
        if t.card_id == f.card_id or t.legend_id != f.legend_id or t.legend_id == "custom":
            raise GameError("You can only merge two copies of the same creature.")
        order = list(game.VARIANTS)
        better_variant = max(t.variant, f.variant, key=order.index)
        upd = {"xp": t.xp + XP_MERGE + f.xp // 2, "grade": max(t.grade, f.grade), "variant": better_variant}
        if better_variant == "alt_art" and t.variant != "alt_art":
            src = art_file(f.card_id)
            if src.exists():
                save_art(t.card_id, src.read_bytes())
            upd["art"] = f"alt:{t.card_id}"
        merged = t.model_copy(update=upd)
        remove_card(f.card_id)
        return _update(merged)


def melt(card_id: str) -> int:
    with _LOCK:
        c = get_card(card_id)
        if not c:
            raise GameError("That card isn't in your binder.")
        value = melt_value(c)
        remove_card(card_id)
        data = load()
        _grant(data, snow=value)
        save(data)
        return value


def polish(card_id: str) -> CardRecord:
    with _LOCK:
        c = get_card(card_id)
        if not c:
            raise GameError("That card isn't in your binder.")
        cost = polish_cost(c)
        if cost is None:
            raise GameError("Polishing tops out at Mint 9. Gem Mint 10 only comes out of a pack.")
        data = load()
        if data["snow"] < cost:
            raise GameError(f"Polishing to {c.grade + 1} costs {cost} snowflakes; you have {data['snow']}.")
        data["snow"] -= cost
        save(data)
        return _update(c.model_copy(update={"grade": c.grade + 1}))


def set_showcase(ids: list[str]) -> list[str]:
    with _LOCK:
        data = load()
        data["showcase"] = [i for i in ids if i in data["cards"]][:3]
        save(data)
        return data["showcase"]


# ---------------------------------------------------------------- trading


def trade_out(card_id: str) -> bytes:
    """Hand a card over: returns its file and removes it from your binder (+5 snowflakes thanks)."""
    with _LOCK:
        f = card_file(card_id)
        if not f.exists() or not get_card(card_id):
            raise GameError("That card isn't in your binder.")
        png = f.read_bytes()
        remove_card(card_id)
        data = load()
        _grant(data, snow=5)
        save(data)
        return png


def import_card(png: bytes) -> tuple[CardRecord, bool, bool]:
    """Import a traded card. Returns (card, already_had_it, friendship_ticket_granted)."""
    card, art = read_card_file(png)
    with _LOCK:
        had = card.card_id in load()["cards"]
        card = add_card(card, source="trade", art=art)
        data = load()
        bonus = False
        if not had and data["friend"] != today():
            data["friend"] = today()
            _grant(data, tickets=1)
            bonus = True
        save(data)
    return card, had, bonus


# ---------------------------------------------------------------- battles


def record_battle(team: list[str], won: bool, rival: str, mode: str, bosses_beaten: list[str],
                  score: str) -> dict:
    """XP to every card that played, tickets, boss cards and badges. Returns what was earned."""
    from .bosses import BOSSES

    with _LOCK:
        data = load()
        rewards = {"xp": XP_WIN if won else XP_LOSS, "tickets": 0, "snow": 0, "cards": [], "badges": [],
                   "level_ups": []}
        for cid in team:
            e = data["cards"].get(cid)
            if not e:
                continue
            before = game.level_for(e.get("xp", 0))
            e["xp"] = e.get("xp", 0) + rewards["xp"]
            e["wins" if won else "losses"] = e.get("wins" if won else "losses", 0) + 1
            if game.level_for(e["xp"]) > before:
                rewards["level_ups"].append(f"{e['name']} reached level {game.level_for(e['xp'])}")
        if mode == "friendly" and won:
            n = data["wins"].get(today(), 0)
            if n < WIN_TICKETS_PER_DAY:
                data["wins"] = {today(): n + 1}
                rewards["tickets"] += 1
        if mode == "gauntlet":
            rewards["tickets"] += len(bosses_beaten)
            data["gauntlet_best"] = max(data["gauntlet_best"], len(bosses_beaten))
        rewards["snow"] = 10 if won else 3
        _grant(data, tickets=rewards["tickets"], snow=rewards["snow"])
        for b in bosses_beaten:
            if b not in data["bosses_beaten"]:
                data["bosses_beaten"].append(b)
                rewards["cards"].append(b)
        if won and "First snowball" not in data["badges"]:
            rewards["badges"].append("First snowball")
        if set(BOSSES) <= set(bosses_beaten) and "North Pole Champion" not in data["badges"]:
            rewards["badges"].append("North Pole Champion")
        data["badges"].extend(rewards["badges"])
        data["battles"] = (data["battles"] + [{
            "at": dt.datetime.now().isoformat(timespec="seconds"), "team": team, "won": won,
            "rival": rival, "mode": mode, "score": score, "bosses": bosses_beaten}])[-100:]
        save(data)
    # Cards whose XP changed are reprinted (their level shows on the card).
    for cid in team:
        c = get_card(cid)
        if c:
            _update(c)
    for b in rewards["cards"]:  # first win over a boss: its Secret card
        add_card(mint_legend(f"boss-{b}", variant="prism", grade=9), source="boss win")
    return rewards


# ---------------------------------------------------------------- the binder page


def binder_score(data: dict | None = None) -> dict:
    data = data or load()
    best: dict[str, int] = {}
    for e in data["cards"].values():
        c = CardRecord.model_validate({k: v for k, v in e.items() if k in CardRecord.model_fields})
        key = c.legend_id if c.legend_id != "custom" else c.card_id
        best[key] = max(best.get(key, 0), card_score(c))
    owned_set = {k for k in best if k in LEGENDS}
    bonus = HOUSE_BONUS * len(data["houses_done"]) + (SET_BONUS if len(owned_set) >= SET_SIZE else 0)
    total = sum(best.values()) + bonus
    return {"score": total, "rank": rank_for(total), "bonus": bonus, "unique": len(best),
            "set_owned": len(owned_set)}


def summary() -> dict:
    from .bosses import BOSSES

    data = load()
    cards = [CardRecord.model_validate({k: v for k, v in e.items() if k in CardRecord.model_fields})
             for e in data["cards"].values()]
    meta = data["cards"]
    views = []
    copies: dict[str, int] = {}
    for c in cards:
        copies[c.legend_id] = copies.get(c.legend_id, 0) + 1
    for c in sorted(cards, key=lambda c: meta[c.card_id].get("added_at", ""), reverse=True):
        v = c.view()
        v.update({k: meta[c.card_id].get(k) for k in ("source", "added_at", "wins", "losses")})
        v["copies"] = copies[c.legend_id] if c.legend_id != "custom" else 1
        views.append(v)
    slots = []
    for lid, L in sorted(LEGENDS.items(), key=lambda kv: kv[1]["no"]):
        mine = [v for v in views if v["legend_id"] == lid]
        best = max(mine, key=lambda v: v["score"], default=None)
        slots.append({"legend_id": lid, "no": L["no"], "name": L["name"], "species": L["species"],
                      "house": L["house"], "rarity": L["rarity"], "owned": bool(mine), "copies": len(mine),
                      "best": best["card_id"] if best else None})
    for i, b in enumerate(BOSSES):
        mine = [v for v in views if v["legend_id"] == f"boss-{b}"]
        slots.append({"legend_id": f"boss-{b}", "no": SET_SIZE + 1 + i, "name": BOSSES[b]["name"],
                      "species": BOSSES[b]["species"], "house": BOSSES[b]["house"], "rarity": "Secret",
                      "owned": bool(mine), "copies": len(mine), "best": mine[0]["card_id"] if mine else None})
    score = binder_score(data)
    return {
        "collector": data["collector"], "cards": views, "slots": slots, **score,
        "tickets": data["tickets"], "snow": data["snow"], "daily_ready": data["daily"] != today(),
        "packs_opened": data["packs_opened"], "pity": {"since": data["packs_since_hit"], "every": game.PITY_PACKS},
        "wins_today": data["wins"].get(today(), 0), "win_tickets_per_day": WIN_TICKETS_PER_DAY,
        "battles": data["battles"][-12:][::-1], "badges": data["badges"], "showcase": data["showcase"],
        "bosses_beaten": data["bosses_beaten"], "gauntlet_best": data["gauntlet_best"],
        "houses_done": data["houses_done"], "set_size": SET_SIZE,
        "houses": {k: {"glyph": v["glyph"], "motto": v["motto"], "beats": v["beats"], "verb": v["verb"],
                       "style": v["style"], "colour": "#%02x%02x%02x" % v["colour"]}
                   for k, v in game.HOUSES.items()},
        "level_xp": LEVEL_XP, "snow_per_ticket": SNOW_PER_TICKET,
    }


# ---------------------------------------------------------------- Series 1 migration


def _migrate_series_1(data: dict) -> None:
    """Series 1 binders (binder.json, athlete cards) become custom Series 2 cards, art cropped
    from the old card face, so nobody loses a card they made."""
    old = root() / "binder.json"
    if not old.exists():
        return
    try:
        s1 = json.loads(old.read_text())
    except ValueError:
        return
    import random

    data["collector"] = s1.get("collector", "")
    for cid, e in (s1.get("cards") or {}).items():
        if e.get("boss") or e.get("rarity") not in game.RATING_RANGE:
            continue
        png = root() / "cards" / f"{cid}.png"
        if not png.exists():
            continue
        try:
            img = Image.open(png).convert("RGB")
            art = img.crop((0, 0, img.width, int(img.width * 1.1)))
            buf = io.BytesIO()
            art.save(buf, format="JPEG", quality=88)
            save_art(cid, buf.getvalue())
            rnd = random.Random(cid)
            lo, hi = game.RATING_RANGE[e["rarity"]]
            house = e.get("house") if e.get("house") in game.HOUSES else "Frost"
            card = mint(card_id=cid, legend_id="custom", name=e.get("name", "Legend")[:40], species="Series 1 legend",
                        house=house, rarity=e["rarity"], base_rating=rnd.randint(lo, hi),
                        ability=rnd.choice(sorted(game.ABILITIES)), flavour=(e.get("origin") or "")[:300],
                        title=(e.get("title") or "")[:80], department=(e.get("department") or "")[:60],
                        art=f"custom:{cid}", series="S1", grade=8, minted_by=e.get("minted_by") or "")
            print_card(card)
            data["cards"][cid] = _entry(card, "series 1", data)
        except Exception:  # noqa: BLE001 - a bad old card never blocks the binder
            continue
