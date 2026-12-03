"""HTTP routes for the card game page (static/cards.html): binder, economy, card files, bosses.

Workflows (Card Pack, Snowball Showdown, Make Your Own Card) run through the same /api/runs
endpoints as the workshop, so their traces show up the same way. Everything here reads and
writes the local binder only; nothing calls a model.
"""
from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ..cards import binder, game
from ..cards.art import LEGEND_ASSETS, legend_art
from ..cards.bosses import ASSETS as BOSS_ASSETS, BOSSES, boss_art, boss_card, boss_png
from ..cards.sets import ABILITIES, LEGENDS, SET_CODE, SET_NAME, SET_SIZE

router = APIRouter(prefix="/api/cards")

# Who does what in the card game graphs, for the live timeline (matched on node-name parts).
CARD_ROLES = [
    ("printer", "Press", "Prints a card (paints only an Alt Art pull)"),
    ("announcer", "Frost", "Hypes the pulls"),
    ("rival_coach", "Rival coach", "Picks the rival's move"),
    ("commentator", "Frost", "Commentator"),
    ("resolve", "Referee", "Resolves the turn (plain Python, seeded)"),
    ("showdown_turn", "You", "Your move"),
    ("showdown_gift", "You", "Pick a Gauntlet gift"),
    ("showdown_wrap", "Scorekeeper", "Tallies the match"),
    ("finale", "Bow", "Replay GIF and rewards"),
    ("pack_finish", "Bow", "Pack GIF and summary"),
]


def _bad(e: Exception):
    raise HTTPException(422, str(e))


# ---------------------------------------------------------------- reading


@router.get("/binder")
def get_binder():
    return binder.summary()


@router.get("/rules")
def rules():
    """Every number the How to play tab shows, straight from the rules engine."""
    return {
        "set": {"name": SET_NAME, "code": SET_CODE, "size": SET_SIZE},
        "rating_range": game.RATING_RANGE, "houses": binder.summary()["houses"],
        "house_shape": {k: dict(zip(("cheer", "throw", "dash"), v["shape"])) for k, v in game.HOUSES.items()},
        "abilities": ABILITIES, "super_effective": game.SUPER_EFFECTIVE,
        "crit": {"chance": game.CRIT_CHANCE, "mult": game.CRIT_MULT},
        "variants": {k: {"label": v[0], "score_mult": v[1], "melt_mult": v[2]} for k, v in game.VARIANTS.items()},
        "grades": game.GRADE_NAMES, "grade_odds": game.GRADE_WEIGHTS,
        "level_xp": game.LEVEL_XP, "xp": {"win": game.XP_WIN, "loss": game.XP_LOSS, "merge": game.XP_MERGE},
        "rarity_points": game.RARITY_POINTS, "melt": game.MELT, "pack_slots": game.PACK_SLOTS,
        "variant_odds": game.VARIANT_WEIGHTS, "alt_art_chance": game.ALT_ART_CHANCE,
        "pity_packs": game.PITY_PACKS, "snow_per_ticket": game.SNOW_PER_TICKET,
        "welcome_tickets": game.WELCOME_TICKETS, "win_tickets_per_day": game.WIN_TICKETS_PER_DAY,
        "house_bonus": game.HOUSE_BONUS, "set_bonus": game.SET_BONUS, "ranks": game.RANKS,
        "quiz": game.QUIZ, "custom_rarity": game.CUSTOM_RARITY, "lucky_chance": game.LUCKY_CHANCE,
        "gifts": {k: {"name": v[0], "text": v[1]} for k, v in game.GIFTS.items()},
    }


@router.get("/set")
def set_list():
    out = []
    for lid, L in sorted(LEGENDS.items(), key=lambda kv: kv[1]["no"]):
        out.append({**{k: v for k, v in L.items() if k != "portrait"},
                    "stats": game.stats_for(L["rating"], L["house"], game._tweak(lid)),
                    "ability_name": ABILITIES[L["ability"]]["name"], "ability_text": ABILITIES[L["ability"]]["text"],
                    "art": f"api/cards/legend/{lid}/art.jpg", "image": f"api/cards/legend/{lid}.png", "thumb": f"api/cards/legend/{lid}/thumb.jpg"})
    for b in BOSSES:
        c = boss_card(b)
        out.append({"legend_id": f"boss-{b}", "no": c.no, "name": c.name, "species": c.species,
                    "house": c.house, "rarity": "Secret", "rating": c.base_rating, "ability": c.ability,
                    "flavour": c.flavour, "stats": c.stats, "ability_name": ABILITIES[c.ability]["name"],
                    "ability_text": ABILITIES[c.ability]["text"], "art": f"api/cards/bosses/{b}/art.jpg",
                    "image": f"api/cards/bosses/{b}.png", "thumb": f"api/cards/bosses/{b}/thumb.jpg"})
    return {"name": SET_NAME, "size": SET_SIZE, "cards": out}


@router.get("/legend/{legend_id}/art.jpg")
def legend_art_image(legend_id: str):
    if legend_id not in LEGENDS:
        raise HTTPException(404, "No such creature")
    p = LEGEND_ASSETS / f"{legend_id}.jpg"
    if p.exists():
        return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})
    return Response(legend_art(legend_id), media_type="image/png")


@lru_cache(maxsize=32)
def _legend_png(legend_id: str) -> bytes:
    from ..cards.fx import render_record

    card = binder.mint_legend(legend_id, card_id=f"preview-{legend_id}")
    return render_record(legend_art(legend_id), card)


@lru_cache(maxsize=32)
def _legend_thumb(legend_id: str) -> bytes:
    return _thumb(_legend_png(legend_id))


@router.get("/legend/{legend_id}/thumb.jpg")
def legend_thumb(legend_id: str):
    if legend_id not in LEGENDS:
        raise HTTPException(404, "No such creature")
    return Response(_legend_thumb(legend_id), media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


@router.get("/legend/{legend_id}.png")
def legend_image(legend_id: str):
    if legend_id not in LEGENDS:
        raise HTTPException(404, "No such creature")
    return Response(_legend_png(legend_id), media_type="image/png", headers={"Cache-Control": "max-age=3600"})


# ---------------------------------------------------------------- card files


def _thumb(png: bytes, width: int = 320) -> bytes:
    """A small JPEG for grids: a full card PNG is about 1 MB."""
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("RGB")
    img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=84)
    return out.getvalue()


@lru_cache(maxsize=256)
def _card_thumb(card_id: str, seal: str, grade: int, xp: int) -> bytes:
    return _thumb(binder.card_file(card_id).read_bytes())


@lru_cache(maxsize=48)
def _motion(card_id: str, seal: str, grade: int, xp: int, kind: str) -> bytes:
    from ..cards.fx import holo_for, reveal_gif

    card = binder.get_card(card_id)
    png = binder.card_file(card_id).read_bytes()
    return holo_for(png, card.variant) if kind == "holo" else reveal_gif(png, card.rarity, card.variant)


@router.get("/card/{card_id}/{kind}")
def card_file(card_id: str, kind: str, download: int = 0):
    card = binder.get_card(card_id)
    f = binder.card_file(card_id)
    if card is None or not f.exists() or kind not in ("png", "thumb", "holo", "reveal"):
        raise HTTPException(404, "No such card")
    if kind == "thumb":
        return Response(_card_thumb(card_id, card.seal, card.grade, card.xp), media_type="image/jpeg")
    stem = f"{card.name.replace(' ', '-')}-{card.rarity}-{card_id}"
    if kind == "png":
        headers = {"Content-Disposition": f'attachment; filename="{stem}.png"'} if download else {}
        return FileResponse(f, media_type="image/png", headers=headers)
    gif = _motion(card_id, card.seal, card.grade, card.xp, kind)
    headers = {"Content-Disposition": f'attachment; filename="{stem}-{kind}.gif"'} if download else {}
    return Response(gif, media_type="image/gif", headers=headers)


@router.delete("/card/{card_id}")
def remove(card_id: str):
    if not binder.remove_card(card_id):
        raise HTTPException(404, "No such card")
    return {"ok": True}


@router.post("/card/{card_id}/trade")
def trade(card_id: str):
    """Hand a card to a coworker: download its file; it leaves your binder (+5 snowflakes)."""
    card = binder.get_card(card_id)
    try:
        png = binder.trade_out(card_id)
    except binder.GameError as e:
        _bad(e)
    name = f"{card.name.replace(' ', '-')}-{card.rarity}-{card_id}.png"
    return Response(png, media_type="image/png",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/import")
async def import_card(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(413, "That file is too big to be a card.")
    try:
        card, had, bonus = binder.import_card(data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"card": card.view(), "already_had": had, "friendship_ticket": bonus}


# ---------------------------------------------------------------- the economy


@router.post("/collector")
def collector(body: dict):
    return {"collector": binder.set_collector(str(body.get("name", "")))}


@router.post("/daily")
def daily():
    try:
        return {"tickets": binder.claim_daily()}
    except binder.GameError as e:
        _bad(e)


@router.post("/buy-ticket")
def buy_ticket():
    try:
        return {"tickets": binder.buy_ticket()}
    except binder.GameError as e:
        _bad(e)


@router.post("/merge")
def merge(body: dict):
    try:
        before = binder.get_card(str(body.get("target", "")))
        card = binder.merge(str(body.get("target", "")), str(body.get("fodder", "")))
    except binder.GameError as e:
        _bad(e)
    return {"card": card.view(), "levelled": bool(before and card.level > before.level)}


@router.post("/melt")
def melt(body: dict):
    try:
        return {"snow": binder.melt(str(body.get("card_id", ""))), "total": binder.load()["snow"]}
    except binder.GameError as e:
        _bad(e)


@router.post("/melt-duplicates")
def melt_duplicates():
    """Keep the best copy of every creature; melt the rest into snowflakes."""
    seen: set[str] = set()
    extra = []
    showcase = set(binder.load()["showcase"])
    for c in sorted(binder.all_cards(), key=lambda c: (c.card_id in showcase, game.card_score(c)), reverse=True):
        key = c.legend_id if c.legend_id != "custom" else c.card_id
        if key in seen:
            extra.append(c)
        seen.add(key)
    snow = sum(binder.melt(c.card_id) for c in extra)
    return {"melted": len(extra), "snow": snow, "total": binder.load()["snow"]}


@router.post("/polish")
def polish(body: dict):
    try:
        return {"card": binder.polish(str(body.get("card_id", ""))).view()}
    except binder.GameError as e:
        _bad(e)


@router.post("/showcase")
def showcase(body: dict):
    ids = body.get("ids") or []
    return {"showcase": binder.set_showcase([str(i) for i in ids][:3])}


@router.get("/poster.png")
def poster():
    from ..cards.fx import binder_poster

    s = binder.summary()
    ids = s["showcase"] or [c["card_id"] for c in sorted(s["cards"], key=lambda c: -c["score"])[:3]]
    pngs = [binder.card_file(i).read_bytes() for i in ids if binder.card_file(i).exists()]
    png = binder_poster(s["collector"], s["score"], s["rank"], f"{s['set_owned']}/{s['set_size']} SET", pngs)
    return Response(png, media_type="image/png",
                    headers={"Content-Disposition": 'inline; filename="my-binder.png"'})


# ---------------------------------------------------------------- shared assets


FONTS = Path(__file__).resolve().parents[1] / "fonts"


@router.get("/fonts/{name}")
def font(name: str):
    f = FONTS / name
    if f.parent != FONTS or f.suffix != ".ttf" or not f.exists():
        raise HTTPException(404, "No such font")
    return FileResponse(f, media_type="font/ttf", headers={"Cache-Control": "max-age=86400"})


@lru_cache(maxsize=1)
def _back() -> bytes:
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
    data = binder.load()
    return {"bosses": [{**boss_card(b).view(), "boss_id": b, "beaten": b in data["bosses_beaten"],
                        "minions": BOSSES[b]["minions"], "image": f"api/cards/bosses/{b}.png",
                        "thumb": f"api/cards/bosses/{b}/thumb.jpg",
                        "art_url": f"api/cards/bosses/{b}/art.jpg"} for b in BOSSES],
            "gauntlet_best": data["gauntlet_best"]}


@router.get("/bosses/{boss_id}/art.jpg")
def boss_art_image(boss_id: str):
    """The boss's raw portrait (small, static): the hero art on the workshop's card-game tiles."""
    if boss_id not in BOSSES:
        raise HTTPException(404, "No such boss")
    p = BOSS_ASSETS / f"{boss_id}.jpg"
    if p.exists():
        return FileResponse(p, media_type="image/jpeg")
    return Response(boss_art(boss_id), media_type="image/png")  # drawn placeholder


@lru_cache(maxsize=8)
def _boss_thumb(boss_id: str) -> bytes:
    return _thumb(_boss_png(boss_id))


@router.get("/bosses/{boss_id}/thumb.jpg")
def boss_thumb(boss_id: str):
    if boss_id not in BOSSES:
        raise HTTPException(404, "No such boss")
    return Response(_boss_thumb(boss_id), media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


@router.get("/bosses/{boss_id}.png")
def boss_image(boss_id: str):
    if boss_id not in BOSSES:
        raise HTTPException(404, "No such boss")
    return Response(_boss_png(boss_id), media_type="image/png")
