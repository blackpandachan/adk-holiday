"""HTTP routes for the card game page (static/cards.html): binder, card files, bosses.

Workflows (Card Pack, Snowball Showdown) run through the same /api/runs endpoints as the
workshop, so their traces show up the same way. Everything here reads and writes the local
binder only; nothing calls a model.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ..cards import binder
from ..cards.bosses import ASSETS as BOSS_ASSETS, BOSSES, boss_art, boss_card, boss_png
from ..cards.game import ARCHETYPE_HOUSE, FOIL, HOUSE_EDGE, RARITY_BUDGET, SPECIAL_BOOST, STAT_LABELS

router = APIRouter(prefix="/api/cards")

# Who does what in the card game graphs, for the live timeline (matched on node-name parts).
CARD_ROLES = [
    ("pack_writer", "Jingle", "Writes all three cards in one call"),
    ("rival_coach", "Rival coach", "Calls the rival's stat"),
    ("commentator", "Frost", "Commentator"),
    ("scoreboard", "Scoreboard", "Loops to the next round or ends"),
    ("resolve", "Referee", "Rules the round (plain Python, seeded)"),
    ("showdown_call", "You", "Your call"),
    ("finale", "Bow", "Replay GIF and your record"),
]
KINDS = {"png": ("png", "image/png"), "holo": ("holo", "image/gif"), "reveal": ("reveal", "image/gif")}


@router.get("/binder")
def get_binder():
    return binder.summary()


@router.get("/rules")
def rules():
    return {"stats": STAT_LABELS, "rarity_budget": RARITY_BUDGET, "foil": FOIL,
            "house_edge": HOUSE_EDGE, "special_boost": SPECIAL_BOOST,
            "archetypes": ARCHETYPE_HOUSE}


@router.post("/collector")
def collector(body: dict):
    return {"collector": binder.set_collector(str(body.get("name", "")))}


@router.get("/card/{card_id}/{kind}")
def card_file(card_id: str, kind: str, download: int = 0):
    if kind not in KINDS:
        raise HTTPException(404, "No such file")
    card = binder.get_card(card_id)
    f = binder.card_file(card_id, KINDS[kind][0])
    if card is None or not f.exists():
        raise HTTPException(404, "No such card")
    name = f"{card.name.replace(' ', '-')}-{card.rarity}-{card_id}{f.suffix if kind == 'png' else '-' + kind + '.gif'}"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'} if download else {}
    return FileResponse(f, media_type=KINDS[kind][1], headers=headers)


@router.delete("/card/{card_id}")
def remove(card_id: str):
    if not binder.remove_card(card_id):
        raise HTTPException(404, "No such card")
    return {"ok": True}


@router.post("/import")
async def import_card(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(413, "That file is too big to be a card.")
    try:
        card, had = binder.import_card(data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"card": card.model_dump(), "already_had": had}


FONTS = Path(__file__).resolve().parents[1] / "fonts"


@router.get("/fonts/{name}")
def font(name: str):
    f = FONTS / name
    if f.parent != FONTS or f.suffix != ".ttf" or not f.exists():
        raise HTTPException(404, "No such font")
    return FileResponse(f, media_type="font/ttf", headers={"Cache-Control": "max-age=86400"})


@lru_cache(maxsize=1)
def _back() -> bytes:
    import io

    from ..cards.fx import card_back

    out = io.BytesIO()
    card_back((600, 993)).save(out, format="PNG", optimize=True)
    return out.getvalue()


@router.get("/back.png")
def back():
    return Response(_back(), media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@lru_cache(maxsize=8)
def _boss_png(boss_id: str) -> bytes:
    return boss_png(boss_id)


@router.get("/bosses")
def bosses():
    beaten = {b.get("boss") for b in binder.load()["battles"] if b.get("winner") == "you"}
    return {"bosses": [{**boss_card(b).model_dump(), "boss_id": b, "beaten": b in beaten,
                        "image": f"api/cards/bosses/{b}.png"} for b in BOSSES]}


@router.get("/bosses/{boss_id}/art.jpg")
def boss_art_image(boss_id: str):
    """The boss's raw portrait (small, static): the hero art on the workshop's card-game tiles."""
    if boss_id not in BOSSES:
        raise HTTPException(404, "No such boss")
    p = BOSS_ASSETS / f"{boss_id}.jpg"
    if p.exists():
        return FileResponse(p, media_type="image/jpeg")
    return Response(boss_art(boss_id), media_type="image/png")  # drawn placeholder


@router.get("/bosses/{boss_id}.png")
def boss_image(boss_id: str):
    if boss_id not in BOSSES:
        raise HTTPException(404, "No such boss")
    return Response(_boss_png(boss_id), media_type="image/png")
