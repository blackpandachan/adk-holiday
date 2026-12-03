"""Shared creative variety: art styles, seasonal flavours and "surprise me" picks.

Any form field set to "surprise" (or left empty where a list is offered) is resolved
here with a random choice seeded by the session id, so a rerun of the same session is
stable but every new session gets something different.
"""
from __future__ import annotations

import random

ART_STYLES: dict[str, str] = {
    # Each value is a concrete recipe (medium, light, colour, finish), not a mood word:
    # Google's and OpenAI's guides both say adjectives alone don't render.
    "sports campaign": ("a sports-brand campaign photo: hard on-camera flash freezing the action, "
                        "low angle, 24mm lens close in, saturated colour against deep black, "
                        "light film grain"),
    "stadium action": ("a stadium action photo: subject frozen sharp by strobe while floodlights "
                       "behind smear into streaks, snow lit like sparks, telephoto compression"),
    "editorial": ("a fashion-magazine editorial: seamless single-colour paper backdrop, hard "
                  "direct flash from above, crisp graphic shadow, medium-format sharpness"),
    "claymation": ("a handmade claymation stop-motion still: plasticine with visible fingerprints, "
                   "a miniature set, warm key light and one cold rim light, saturated toy colours"),
    "retro 80s card": ("a 1980s sports trading-card painting: airbrushed chrome highlights, neon "
                       "rim light, a gradient sky with speed lines, slight print grain"),
    "comic book": ("a bold comic-book splash panel: heavy black inks, Ben-Day halftone dots, "
                   "dynamic speed lines, three flat saturated colours"),
    "pixel art": ("detailed 16-bit pixel art, a limited six-colour festive palette, crisp pixels "
                  "with no anti-aliasing, a side-on arcade-game action pose"),
    "3D toy": ("a glossy vinyl collectible figure on a turntable: soft-box key light, crisp rim "
               "light, a solid saturated backdrop, slightly exaggerated proportions"),
    "risograph": ("a two-colour risograph sports poster: fluorescent pink and blue ink on off-white "
                  "paper, visible grain and slight misregistration, bold flat shapes"),
    "papercut": ("layered paper-cut craft art: thick card in four saturated colours, deep drop "
                 "shadows between layers, lit from one side like a lightbox"),
    "gingerbread": ("everything built from gingerbread, royal icing and boiled sweets, shot like "
                    "bakery macro photography with a hard side light and crumbs in focus"),
    "neon noir": ("a neon-lit night scene: rain-slick ground, reflections in puddles, a teal and "
                  "magenta grade, cinematic 2.39 widescreen feel, haze in the light beams"),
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
    # Bold, high-contrast sets: one hero colour, one festive accent, one neutral.
    "classic": ["signal red", "evergreen", "gold"],
    "frosted": ["ice blue", "chrome silver", "jet black"],
    "candy cane": ["peppermint red", "bright white", "mint"],
    "midnight": ["midnight navy", "starlight silver", "champagne gold"],
    "gingerbread": ["toasted brown", "icing white", "gumdrop red"],
    "aurora": ["electric teal", "ultraviolet", "aurora green"],
    "black ice": ["jet black", "white", "hazard red"],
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
