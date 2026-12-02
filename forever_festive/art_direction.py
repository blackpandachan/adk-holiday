"""House art direction for every image the workshop makes.

Why this exists: the first live runs looked like generic stock Christmas (fireplace bokeh,
wooden tables, soft watercolour) and nothing tied them to PUMA. The rules below come from
Google's Nano Banana prompting guides (Cloud blog "Ultimate prompting guide for Nano
Banana", DeepMind prompt guide, "7 tips for Nano Banana Pro"), OpenAI's GPT Image
prompting guide and the strongest community guides (fal.ai). They agree on:

  * write narrative sentences, not keyword lists, and say what the image is FOR;
  * order: subject -> action -> setting -> composition/camera -> lighting/colour -> style;
  * swap adjectives for things the model can render ("hard on-camera flash", "24mm lens
    a hand's width from the shoe", "seamless cherry-red paper backdrop");
  * frame positively ("plain, unbranded side panels") rather than listing what to avoid;
  * with references, name each image's role and list what must stay the same.

The brand layer: PUMA is sport and street culture, speed and attitude. So every image is a
sports-campaign moment (motion, low hero angles, hard light, bold colour blocking), each
silhouette brings its own culture (terrace football, motorsport, b-boy, 80s running), and
the festive part is the twist, not the whole picture. Logos and lettering are still never
drawn by the model; the card renderer adds all type.
"""
from __future__ import annotations

# Shared by every director/art-director instruction. Kept short: flash-lite follows short
# rules better than long ones.
HOUSE_LOOK = (
    "House look, PUMA North Pole holiday campaign: a sports-brand campaign image first, festive "
    "second. Energy and attitude: motion, mid-action moments, low hero angles, wide lenses close "
    "to the subject, hard flash or stadium light, crisp shadows. Bold graphic colour: two or three "
    "saturated colours blocked against black or a single seamless colour, never muddy sepia. Real "
    "materials and imperfections (grain, stitching, scuffs, real snow). Festive through one clever "
    "twist (a candy-cane race kerb, a gingerbread stadium, snow kicked up like spray), not through "
    "clutter. Avoid the generic holiday look: no cosy fireplace bokeh, wooden tables, sepia "
    "vintage or soft watercolour mush unless the chosen style asks for it."
)

PROMPT_RECIPE = (
    "Write image_prompt as 4 to 7 plain sentences in this order: (1) what the image is for, e.g. "
    "'A hero image for a bold sports-brand holiday campaign:'; (2) the subject with concrete "
    "materials and colours; (3) the action or moment; (4) the setting, with the one festive twist; "
    "(5) camera: angle, lens and framing; (6) lighting and colour grade; (7) the finish (texture, "
    "grain). Use concrete nouns, not hype words like 'stunning', '8k' or 'masterpiece'. Say what "
    "should be there ('plain unbranded panels', 'empty dark sky') rather than what should not."
)

# Card art is drawn full-bleed under the renderer's type, so the model leaves room for it.
CARD_FRAMING = ("Vertical 4:5 frame. Keep the subject in the upper two thirds; the bottom quarter "
                "is a calm, darker area (floor, snow or shadow) where a title will be printed.")
WIDE_FRAMING = ("Wide 16:9 frame. Put the hero in the left or centre third and keep one side calm "
                "and open.")

# Positive phrasing first (Google's guidance), then the short hard rule live runs needed.
UNBRANDED = ("Clothing, props and surfaces are plain and unbranded, and shoes carry only their "
             "own stitched panels and side stripe: no printed words, numbers, wordmarks, badges "
             "or rings anywhere, tongue labels and heel tabs are blank, and no captions or "
             "watermarks.")

# Each catalog silhouette carries its own culture, so a Speedcat never lands in the same
# generic scene as a Palermo. Directors weave this in; it is the main brand tie-in.
SILHOUETTE_CULTURE = {
    "suede-classic": ("street and b-boy culture since 1968: a breaking cypher on a snowy rooftop, "
                      "boombox, cardboard dance floor, flash-lit night"),
    "palermo": ("football terrace culture: floodlit terraces, scarves held high, flares of red smoke, "
                "a frozen pitch"),
    "speedcat": ("motorsport: pit lane, race-track kerbs, tyre smoke, tail-light streaks, "
                 "a driver's-eye view of the start line"),
    "rs-x": ("80s and 90s running tech: a neon-lit indoor track, chunky retro gear, "
             "VHS-era colour, speed lines"),
    "upload": "sport and street culture: pick the sport that best fits this shoe",
}


def culture_for(product_id: str) -> str:
    return SILHOUETTE_CULTURE.get(product_id, SILHOUETTE_CULTURE["upload"])


def director_rules(framing: str) -> str:
    """The block every creative-director instruction ends with."""
    return f" {HOUSE_LOOK} {PROMPT_RECIPE} {framing}"
