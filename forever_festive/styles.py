"""Shared creative variety: art styles, seasonal flavours and "surprise me" picks.

Any form field set to "surprise" (or left empty where a list is offered) is resolved
here with a random choice seeded by the session id, so a rerun of the same session is
stable but every new session gets something different.
"""
from __future__ import annotations

import random

ART_STYLES: dict[str, str] = {
    "editorial": "festive sports-editorial photography, dramatic rim light, shallow depth of field",
    "claymation": "handmade claymation stop-motion look, visible fingerprints in the clay, cosy miniature set",
    "felt diorama": "macro photo of a handcrafted felt and wool diorama, cotton-ball snow, warm studio light",
    "retro 80s card": "1980s trading card airbrush art, chrome highlights, neon rim light, film grain",
    "watercolor": "loose watercolor and ink illustration on textured paper, soft bleeding edges",
    "comic book": "bold comic book inks, halftone dots, dynamic speed lines, saturated flat colours",
    "pixel art": "detailed 16-bit pixel art, limited festive palette, crisp pixels, no anti-aliasing",
    "3D toy": "glossy vinyl collectible toy figure, soft-box studio lighting, pastel backdrop",
    "storybook": "vintage mid-century children's storybook illustration, gouache texture, gentle colours",
    "papercut": "layered paper-cut craft art, visible paper depth and drop shadows, lantern glow",
    "gingerbread": "everything made of gingerbread, royal icing and candy, bakery macro photography",
    "neon noir": "neon-lit night scene, rain reflections, cinematic teal and magenta grade",
}

SEASONS: dict[str, str] = {
    "christmas": "Christmas: evergreen trees, twinkling lights, wrapped gifts",
    "winter solstice": "winter solstice: longest night, candles, stars, deep blue snowfields",
    "hanukkah": "Hanukkah: menorah glow, blue and silver, gelt and dreidels",
    "lunar new year": "Lunar New Year: red lanterns, paper cuttings, fireworks, gold accents",
    "new year's eve": "New Year's Eve: countdown clocks, confetti, sparklers, midnight skyline",
    "diwali": "Diwali: diyas and rangoli, warm marigold and gold light",
    "snow day": "a snow day: sledding hills, snowmen, mittens and hot cocoa",
    "kwanzaa": "Kwanzaa: kinara candles in red, black and green, harvest table",
}

PALETTES: dict[str, list[str]] = {
    "classic": ["cranberry red", "evergreen", "gold"],
    "frosted": ["ice blue", "silver", "white"],
    "candy cane": ["peppermint red", "white", "mint"],
    "midnight": ["midnight navy", "starlight silver", "champagne"],
    "gingerbread": ["toasted brown", "icing white", "gumdrop red"],
    "aurora": ["teal", "violet", "aurora green"],
    "cocoa": ["cocoa brown", "marshmallow cream", "cinnamon"],
    "disco ball": ["mirror silver", "hot pink", "electric blue"],
}

SURPRISE = "surprise"


def rng_for(session_id: str, salt: str = "") -> random.Random:
    return random.Random(f"{session_id}:{salt}")


def pick(value: str | None, options: dict, rnd: random.Random) -> str:
    """Return a known key: the requested one, or a random one for '', None or 'surprise'."""
    v = (value or "").strip().lower()
    if v in options:
        return v
    if v and v != SURPRISE:
        return v  # free text: the person's own idea, used as written (forms bound its length)
    return rnd.choice(sorted(options))


def style_prompt(style: str) -> str:
    return ART_STYLES.get(style, style)
