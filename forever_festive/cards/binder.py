"""Your binder: the local card collection, card files for trading, battle record and badges.

Everything lives in <output dir>/binder/ on your own machine:
    binder.json          collector name, cards, battle log, badges, daily pack claims
    cards/<id>.png       the card (with its CardRecord embedded, so the PNG *is* the trade file)
    cards/<id>-holo.gif  foil shine
    cards/<id>-reveal.gif  flip-from-the-back reveal
There is no server: trading means sending the PNG to a coworker, who imports it.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import threading
import uuid
from pathlib import Path

from PIL import Image, PngImagePlugin

from ..outputs import output_root
from .game import FOIL, CardRecord, seal_for, validate_card

CHUNK = "puma-north-pole-card"
_LOCK = threading.RLock()


def root() -> Path:
    return output_root() / "binder"


def _path() -> Path:
    return root() / "binder.json"


def _empty() -> dict:
    return {"collector": "", "cards": {}, "battles": [], "badges": [], "daily": []}


def load() -> dict:
    with _LOCK:
        try:
            data = json.loads(_path().read_text())
        except (OSError, ValueError):
            return _empty()
        return {**_empty(), **data}


def save(data: dict) -> None:
    with _LOCK:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
        tmp.replace(p)


def collector() -> str:
    return load().get("collector") or "You"


def set_collector(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()[:30]
    with _LOCK:
        data = load()
        data["collector"] = name
        save(data)
    return name


def new_id(seed: str | None = None) -> str:
    return (seed and re.sub(r"[^a-z0-9]", "", seed.lower())[:12]) or uuid.uuid4().hex[:12]


def mint(**fields) -> CardRecord:
    """A sealed, legal CardRecord from game fields."""
    fields.setdefault("foil", FOIL.get(fields.get("rarity", ""), "matte"))
    fields.setdefault("minted_at", dt.datetime.now().isoformat(timespec="seconds"))
    fields.setdefault("minted_by", collector())
    card = CardRecord(**fields)
    return card.model_copy(update={"seal": seal_for(card)})


# ---------------------------------------------------------------- card files


def embed(png: bytes, card: CardRecord) -> bytes:
    """Write the CardRecord into the PNG as a text chunk. The pixels are unchanged."""
    img = Image.open(io.BytesIO(png))
    info = PngImagePlugin.PngInfo()
    info.add_itxt(CHUNK, card.model_dump_json())
    out = io.BytesIO()
    img.save(out, format="PNG", pnginfo=info, optimize=True)
    return out.getvalue()


def read_card_file(data: bytes) -> CardRecord:
    """Raises ValueError with a friendly message for anything that isn't a legal card."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        raw = (getattr(img, "text", None) or {}).get(CHUNK) or img.info.get(CHUNK)
    except Exception as e:  # noqa: BLE001 - any unreadable upload
        raise ValueError("That file isn't a card image.") from e
    if not raw:
        raise ValueError("That image isn't a Holiday Legends card file (no card data inside). "
                         "Send the card PNG from the binder, not a screenshot.")
    try:
        card = CardRecord.model_validate_json(raw)
    except ValueError as e:
        raise ValueError("The card data inside that file is damaged.") from e
    problem = validate_card(card)
    if problem:
        raise ValueError(f"Krampus confiscated that card: {problem}.")
    return card


# ---------------------------------------------------------------- collection


def card_file(card_id: str, kind: str = "png") -> Path:
    suffix = {"png": ".png", "holo": "-holo.gif", "reveal": "-reveal.gif"}[kind]
    return root() / "cards" / f"{card_id}{suffix}"


def add_card(card: CardRecord, png: bytes, *, holo: bytes | None = None,
             reveal: bytes | None = None, source: str = "minted") -> CardRecord:
    with _LOCK:
        data = load()
        owners = list(card.owners)
        me = collector()
        if not owners or owners[-1] != me:
            owners.append(me)
        card = card.model_copy(update={"owners": owners[-8:]})
        d = root() / "cards"
        d.mkdir(parents=True, exist_ok=True)
        card_file(card.card_id).write_bytes(embed(png, card))
        if holo:
            card_file(card.card_id, "holo").write_bytes(holo)
        if reveal:
            card_file(card.card_id, "reveal").write_bytes(reveal)
        entry = {**card.model_dump(), "source": source,
                 "added_at": dt.datetime.now().isoformat(timespec="seconds"),
                 "wins": data["cards"].get(card.card_id, {}).get("wins", 0),
                 "losses": data["cards"].get(card.card_id, {}).get("losses", 0)}
        data["cards"][card.card_id] = entry
        save(data)
        return card


def import_card(png: bytes) -> tuple[CardRecord, bool]:
    """Import a traded card file. Returns (card, already_had_it)."""
    card = read_card_file(png)
    had = card.card_id in load()["cards"]
    from .fx import holo_for, reveal_gif  # local import: fx pulls in the renderer

    flat = _flatten(png)
    card = add_card(card, flat, holo=holo_for(flat, card.rarity), reveal=reveal_gif(flat, card.rarity),
                    source="trade")
    return card, had


def _flatten(png: bytes) -> bytes:
    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, format="PNG")
    return out.getvalue()


def get_card(card_id: str) -> CardRecord | None:
    entry = load()["cards"].get(card_id)
    if not entry:
        return None
    return CardRecord.model_validate({k: v for k, v in entry.items() if k in CardRecord.model_fields})


def remove_card(card_id: str) -> bool:
    with _LOCK:
        data = load()
        if data["cards"].pop(card_id, None) is None:
            return False
        save(data)
    for kind in ("png", "holo", "reveal"):
        card_file(card_id, kind).unlink(missing_ok=True)
    return True


def record_battle(you_id: str, rival_id: str, rival_name: str, winner: str, score: str,
                  boss: str | None = None) -> list[str]:
    """Log a match; returns any newly earned badges."""
    with _LOCK:
        data = load()
        data["battles"].append({"at": dt.datetime.now().isoformat(timespec="seconds"),
                                "card": you_id, "rival": rival_id, "rival_name": rival_name,
                                "winner": winner, "score": score, "boss": boss})
        data["battles"] = data["battles"][-200:]
        entry = data["cards"].get(you_id)
        if entry is not None:
            key = "wins" if winner == "you" else "losses" if winner == "rival" else None
            if key:
                entry[key] = entry.get(key, 0) + 1
        new = []
        if winner == "you":
            new.append("First snowball")
            if boss:
                new.append(f"Beat {rival_name}")
        from .bosses import BOSSES

        beaten = {b.get("boss") for b in data["battles"] if b.get("winner") == "you" and b.get("boss")}
        if set(BOSSES) <= beaten:
            new.append("North Pole Champion")
        fresh = [b for b in new if b not in data["badges"]]
        data["badges"].extend(fresh)
        save(data)
        return fresh


def today() -> str:
    return dt.date.today().isoformat()


def daily_claimed(day: str | None = None) -> bool:
    return (day or today()) in load()["daily"]


def claim_daily(day: str | None = None) -> None:
    with _LOCK:
        data = load()
        day = day or today()
        if day not in data["daily"]:
            data["daily"].append(day)
            data["daily"] = data["daily"][-60:]
            save(data)


def summary() -> dict:
    """What the binder page shows: cards, set completion, record, badges."""
    from .game import ARCHETYPE_HOUSE, HOUSES, RARITIES

    data = load()
    cards = sorted(data["cards"].values(), key=lambda c: c.get("added_at", ""), reverse=True)
    owned = {c["archetype"] for c in cards if not c.get("boss")}
    slots = []
    for arch, house in ARCHETYPE_HOUSE.items():
        mine = [c for c in cards if c["archetype"] == arch]
        best = max(mine, key=lambda c: RARITIES.index(c["rarity"]), default=None)
        slots.append({"archetype": arch, "house": house, "owned": bool(mine),
                      "best": best["card_id"] if best else None,
                      "best_rarity": best["rarity"] if best else None})
    wins = sum(1 for b in data["battles"] if b["winner"] == "you")
    return {
        "collector": data.get("collector") or "",
        "cards": cards,
        "slots": slots,
        "set_progress": {"owned": len(owned & set(ARCHETYPE_HOUSE)), "total": len(ARCHETYPE_HOUSE)},
        "record": {"wins": wins, "played": len(data["battles"])},
        "battles": data["battles"][-12:][::-1],
        "badges": data["badges"],
        "daily_claimed": daily_claimed(),
        "houses": {k: {"glyph": v["glyph"], "motto": v["motto"], "beats": v["beats"],
                       "verb": v["verb"], "colour": "#%02x%02x%02x" % v["colour"]}
                   for k, v in HOUSES.items()},
    }
