"""The North Pole Bosses: secret rares, and the four fights of the North Pole Gauntlet.

Each boss leads a team of three from its house. Beat a boss in the Gauntlet to win its Secret
card (or pull one from a pack's hit slot, about 1 in 70 packs). Portraits live in
cards/assets/bosses/<id>.jpg (made once with scripts/make_boss_art.py); without them a drawn
placeholder is used, so everything works offline.
"""
from __future__ import annotations

from pathlib import Path

from ..render import placeholder_art
from .game import CardRecord, seal_for
from .sets import SET_SIZE

ASSETS = Path(__file__).parent / "assets" / "bosses"

# Gauntlet order: easiest first.
BOSSES: dict[str, dict] = {
    "the_yeti": dict(
        name="The Yeti", species="Night Shift Logistics", house="Evergreen", rating=86,
        ability="avalanche", minions=["bramble", "moss"],
        flavour="Loads the sleigh while everyone sleeps. The depot is always spotless by sunrise.",
        portrait=("A huge shaggy white yeti in a bright orange logistics vest and ear muffs, "
                  "sprinting across a moonlit loading dock with a tower of wrapped parcels, "
                  "joyful, mid-action"),
        taunt_style="friendly gentle giant who talks about shipping deadlines",
    ),
    "befana": dict(
        name="Befana", species="Chief Gifting Officer", house="Tinsel", rating=88,
        ability="snow_angel", minions=["waddles", "gilda"],
        flavour="Sweeps across the rooftops of the world on the twelfth night. Never needs tape.",
        portrait=("A spry, elegant old woman from Italian folklore in a patchwork shawl over a "
                  "sleek red running jacket, riding a broom fast over snowy terracotta rooftops at "
                  "dusk, a sack of gifts trailing ribbons"),
        taunt_style="warm, witty grandmother who teases kindly",
    ),
    "jack_frost": dict(
        name="Jack Frost", species="Facilities Manager", house="Frost", rating=89,
        ability="freeze", minions=["fjord", "sable"],
        flavour="Every window wears his handwriting. He has never once approved a space heater.",
        portrait=("A lanky frost sprite with icy blue hair and a crystalline hi-vis vest over a "
                  "sleek white athletic kit, holding a frozen wrench, leaping over a snowy "
                  "rooftop with frost spiralling from their fingertips"),
        taunt_style="cool, smug building manager obsessed with the thermostat",
    ),
    "krampus": dict(
        name="Krampus", species="Head of Audit", house="Ember", rating=93,
        ability="blizzard", minions=["toasty", "comet"],
        flavour="Has audited the North Pole every December since records began. Nobody passes first time.",
        portrait=("A towering horned folklore winter creature in a sharp charcoal three-piece suit "
                  "and reading glasses, holding a clipboard and a fistful of red pens, "
                  "mid-stride through a snowy floodlit stadium tunnel, dramatic, funny, not scary"),
        taunt_style="dry, pedantic auditor who speaks in compliance jargon",
    ),
}


def boss_card(boss_id: str, card_id: str | None = None, variant: str = "prism",
              grade: int = 9) -> CardRecord:
    b = BOSSES[boss_id]
    card = CardRecord(
        card_id=card_id or f"boss-{boss_id}", legend_id=f"boss-{boss_id}",
        no=SET_SIZE + 1 + list(BOSSES).index(boss_id), name=b["name"], species=b["species"],
        house=b["house"], rarity="Secret", base_rating=b["rating"], variant=variant, grade=grade,
        ability=b["ability"], flavour=b["flavour"], art=f"boss:{boss_id}",
        minted_at="2026-12-01T00:00:00", minted_by="North Pole",
    )
    return card.model_copy(update={"seal": seal_for(card)})


def boss_art(boss_id: str) -> bytes:
    p = ASSETS / f"{boss_id}.jpg"
    return p.read_bytes() if p.exists() else placeholder_art(BOSSES[boss_id]["name"])


def boss_png(boss_id: str) -> bytes:
    from .fx import render_record

    return render_record(boss_art(boss_id), boss_card(boss_id))
