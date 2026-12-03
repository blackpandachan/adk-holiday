"""Card art: where each card's picture comes from, and the prompts that paint it.

* Set creatures share committed base art (cards/assets/legends/<id>.jpg): free to print.
* Bosses: cards/assets/bosses/<id>.jpg.
* Alt Art pulls and custom cards keep their own painted image in the binder (binder/art/).
Missing base art falls back to a drawn placeholder, so nothing ever breaks offline.
"""
from __future__ import annotations

from pathlib import Path

from ..render import placeholder_art
from .sets import LEGENDS

LEGEND_ASSETS = Path(__file__).parent / "assets" / "legends"

SET_LOOK = ("Premium collectible trading-card-game illustration, like key art from a high-end "
            "animated film: a painterly 3D render, cinematic rim light, crisp detail on fur, "
            "feathers and fabric, real snow particles, rich saturated colour against a deep "
            "night-blue or black background. Majestic and playful at once. The creature fills the "
            "frame in a dynamic hero pose, wearing real sports and festive gear.")
HOUSE_LIGHT = {"Frost": "icy blue and silver light", "Ember": "warm red and gold firelight",
               "Tinsel": "sparkling gold and magenta fairy light", "Evergreen": "deep green and lantern-amber light"}
ALT_STYLES = [
    "a hand-printed Japanese woodblock print with bold outlines and a snowy wave",
    "a luminous stained-glass window with leaded outlines",
    "a neon synthwave poster with a glowing grid and chrome snow",
    "a gilded art nouveau poster with ornate gold filigree and flowing hair-like lines",
    "a cosy claymation still with fingerprints in the plasticine",
    "a vintage 1950s travel poster in flat screen-printed colours",
    "a dreamy watercolour on textured paper with gold leaf accents",
]


def legend_prompt(leg: dict) -> str:
    return (f"{SET_LOOK} The creature: {leg['portrait']}. Lit with {HOUSE_LIGHT[leg['house']]}. "
            "No people.")


def alt_art_prompt(name: str, species: str, house: str, style: str) -> str:
    return (f"Special illustration rare trading-card art. Keep the creature from Image 1 "
            f"({name} the {species}) recognisable: same species, colours and gear. Re-imagine the "
            f"whole picture as {style}, in an extraordinary festive scene, full-bleed art, "
            f"{HOUSE_LIGHT.get(house, 'festive light')}. No text.")


def legend_art(legend_id: str) -> bytes:
    p = LEGEND_ASSETS / f"{legend_id}.jpg"
    return p.read_bytes() if p.exists() else placeholder_art(LEGENDS[legend_id]["name"])


def base_art(art_key: str) -> bytes:
    """The picture for an art key: legend:<id>, boss:<id>; binder images are read by the binder."""
    kind, _, ref = art_key.partition(":")
    if kind == "legend":
        return legend_art(ref)
    if kind == "boss":
        from .bosses import boss_art

        return boss_art(ref)
    raise KeyError(art_key)
