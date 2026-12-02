"""The North Pole Bosses: four rival cards, one per house, to battle in Snowball Showdown.

Beat all four for the North Pole Champion badge; beating a boss also wins you their card.
Portraits live in cards/assets/bosses/<id>.jpg (made once with scripts/make_boss_art.py);
without them a drawn placeholder is used, so everything works offline.
"""
from __future__ import annotations

from pathlib import Path

from ..render import placeholder_art
from .game import CardRecord, balance_stats, seal_for

ASSETS = Path(__file__).parent / "assets" / "bosses"

BOSSES: dict[str, dict] = {
    "krampus": dict(
        name="Krampus", title="Head of Audit", archetype="krampus the auditor", house="Ember",
        rarity="Mythic", department="Audit",
        special="Naughty List Review: doubles down on every expense claim",
        catchphrase="Receipts. All of them. Now.",
        origin="Krampus has audited the North Pole every December since records began. "
               "Nobody has ever passed on the first try, but legend says one elf came close.",
        lean={"festive_spirit": 60, "sleigh_speed": 95, "gift_wrapping": 45, "snowball_aim": 90},
        portrait=("A towering horned folklore winter creature in a sharp charcoal three-piece suit "
                  "and reading glasses, holding a clipboard and a fistful of red pens, "
                  "mid-stride through a snowy floodlit stadium tunnel, dramatic, funny, not scary"),
        taunt_style="dry, pedantic auditor who speaks in compliance jargon",
    ),
    "jack_frost": dict(
        name="Jack Frost", title="Facilities Manager", archetype="jack frost of facilities",
        house="Frost", rarity="Legendary", department="Facilities",
        special="Thermostat Lock: freezes the office at exactly 16 degrees",
        catchphrase="Who touched the thermostat?",
        origin="Jack Frost runs the North Pole's buildings and every window wears his handwriting. "
               "He has never once approved a space heater.",
        lean={"festive_spirit": 55, "sleigh_speed": 70, "gift_wrapping": 80, "snowball_aim": 97},
        portrait=("A lanky frost sprite with icy blue hair and a crystalline hi-vis vest over a "
                  "sleek white athletic kit, holding a frozen wrench, leaping over a snowy "
                  "rooftop with frost spiralling from their fingertips"),
        taunt_style="cool, smug building manager obsessed with the thermostat",
    ),
    "the_yeti": dict(
        name="The Yeti", title="Night Shift Logistics", archetype="yeti of logistics",
        house="Evergreen", rarity="Epic", department="Logistics",
        special="Forklift Hug: lifts a whole pallet of presents at once",
        catchphrase="Every parcel. Every peak. Every night.",
        origin="The Yeti loads the sleigh while everyone sleeps. Nobody has seen them clock in, "
               "but the depot is always spotless by sunrise.",
        lean={"festive_spirit": 70, "sleigh_speed": 85, "gift_wrapping": 60, "snowball_aim": 85},
        portrait=("A huge shaggy white yeti in a bright orange logistics vest and ear muffs, "
                  "sprinting across a moonlit loading dock with a tower of wrapped parcels, "
                  "joyful, mid-action"),
        taunt_style="friendly gentle giant who talks about shipping deadlines",
    ),
    "befana": dict(
        name="Befana", title="Chief Gifting Officer", archetype="befana the gift officer",
        house="Tinsel", rarity="Legendary", department="Gifting",
        special="Broom Express: delivers before you finish asking",
        catchphrase="Good gifts take good timing.",
        origin="Befana sweeps across the rooftops of the world on the twelfth night. "
               "She wraps faster than any elf and she never needs tape.",
        lean={"festive_spirit": 90, "sleigh_speed": 75, "gift_wrapping": 99, "snowball_aim": 50},
        portrait=("A spry, elegant old woman from Italian folklore in a patchwork shawl over a "
                  "sleek red running jacket, riding a broom fast over snowy terracotta rooftops at "
                  "dusk, a sack of gifts trailing ribbons"),
        taunt_style="warm, witty grandmother who teases kindly",
    ),
}


def boss_card(boss_id: str) -> CardRecord:
    b = BOSSES[boss_id]
    card = CardRecord(
        card_id=f"boss-{boss_id}", name=b["name"], title=b["title"], archetype=b["archetype"],
        department=b["department"], house=b["house"], rarity=b["rarity"],
        foil={"Mythic": "prism foil", "Legendary": "gold foil"}.get(b["rarity"], "holo"),
        stats=balance_stats(b["lean"], b["rarity"], b["house"], f"boss/{boss_id}"),
        special=b["special"], catchphrase=b["catchphrase"], origin=b["origin"],
        art_style="campaign photo", season="the holidays", series="North Pole Bosses",
        minted_at="2026-12-01T00:00:00", minted_by="North Pole", boss=True,
    )
    return card.model_copy(update={"seal": seal_for(card)})


def boss_art(boss_id: str) -> bytes:
    p = ASSETS / f"{boss_id}.jpg"
    return p.read_bytes() if p.exists() else placeholder_art(BOSSES[boss_id]["name"])


def boss_png(boss_id: str) -> bytes:
    from .fx import render_record

    return render_record(boss_art(boss_id), boss_card(boss_id))
