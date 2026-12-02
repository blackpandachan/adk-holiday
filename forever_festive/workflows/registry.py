"""What the web UI shows: workflows, their form fields, presets and the advent calendar.

Plain data, no model calls. Field "options" come from the same dicts the workflows use,
so the UI can never offer something a workflow would reject.
"""
from __future__ import annotations

from ..review import catalog
from ..styles import ART_STYLES, PALETTES, SEASONS
from ..cards.bosses import BOSSES
from . import (card_pack, holiday_legends, multiverse, snow_globe, sneaker_lab, snowball_showdown,
               ugly_sweater)


def _opts(d) -> list[str]:
    return ["surprise", *sorted(d)]


def _products() -> list[str]:
    return [p.product_id for p in catalog().values()]


WORKFLOWS = [
    {
        "id": "sneaker_lab", "module": sneaker_lab,
        "title": "North Pole Design Studio",
        "tagline": "Even Santa needs a performance upgrade.",
        "blurb": "Design a limited-edition holiday sneaker on a real silhouette, then get a mini "
                 "campaign: hero shot, two more colorways, a product name, launch copy and a poster.",
        "cost": "about 10 to 14 cents (3 to 4 images)",
        "upload": "Attach a photo of any shoe to design on it instead.",
        "patterns": ["Reference-image conditioning", "Multimodal review loop (max one revision)",
                     "Parallel fan-out: 2 colorways + copywriter", "JoinNode", "Deterministic poster"],
        "steps": ["Jingle writes the creative brief", "Stitch renders the hero shoe on the reference",
                  "Frost reviews it against the reference (one revision allowed)",
                  "In parallel: two colorway edits and Tinsel's launch copy", "Bow lays out the poster"],
        "fields": [
            {"name": "product_id", "label": "Silhouette", "type": "select", "options": ["", *_products()]},
            {"name": "theme", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
            {"name": "palette", "label": "Palette", "type": "select", "options": _opts(PALETTES)},
            {"name": "scene", "label": "Scene", "type": "select", "options": _opts(sneaker_lab.SCENES)},
            {"name": "description", "label": "Your idea", "type": "textarea",
             "placeholder": "Santa's race-day Speedcats with reindeer-grade grip"},
            {"name": "campaign", "label": "Make the campaign poster", "type": "bool", "default": True},
        ],
    },
    {
        "id": "holiday_legends", "module": holiday_legends,
        "title": "Holiday Trading Cards",
        "tagline": "Every employee is a limited edition.",
        "blurb": "Become a collectible holiday legend: archetype, fantasy stats, special ability, "
                 "backstory and a card with a random rarity from Common to Mythic.",
        "cost": "about 3 cents (1 image)",
        "upload": "Attach a selfie, your pet or a toy to star on the card (stays on your machine).",
        "patterns": ["Parallel fan-out: portrait | stats | lore", "JoinNode", "Artifact assembly",
                     "Optional multimodal input"],
        "steps": ["Jingle designs your character", "In parallel: Stitch paints the portrait, Tinsel "
                  "invents stats and writes the lore", "Bow assembles the card and rolls the rarity"],
        "fields": [
            {"name": "display_name", "label": "Name on the card", "type": "text", "placeholder": "Leave empty for a surprise name"},
            {"name": "archetype", "label": "Archetype", "type": "select", "options": _opts(holiday_legends.ARCHETYPES)},
            {"name": "department", "label": "Department", "type": "text", "placeholder": "Finance"},
            {"name": "art_style", "label": "Art style", "type": "select", "options": _opts(ART_STYLES)},
            {"name": "season", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
            {"name": "traits", "label": "Traits (comma separated)", "type": "tags", "placeholder": "fearless, cheerful"},
        ],
    },
    {
        "id": "multiverse", "module": multiverse,
        "title": "The PUMA Multiverse",
        "tagline": "One product. Twelve universes.",
        "blurb": "Send a product into a gingerbread kingdom, a cyberpunk Christmas, an underwater "
                 "reef or a 16-bit video game, keeping it recognisable.",
        "cost": "about 3 cents (1 image)",
        "upload": "Attach a photo of any product to send it through the portal.",
        "patterns": ["Deterministic routing to one of 12 universe directors", "Reference image edit",
                     "Product-fidelity review"],
        "steps": ["The router picks exactly one universe director", "Stitch edits the product into "
                  "the universe", "Frost checks the product still looks like itself"],
        "fields": [
            {"name": "product_id", "label": "Product", "type": "select", "options": ["", *_products()]},
            {"name": "universe", "label": "Universe", "type": "select", "options": _opts(multiverse.UNIVERSES)},
            {"name": "brief", "label": "Direction", "type": "textarea", "placeholder": "hero shot at the cookie castle gates"},
        ],
    },
    {
        "id": "ugly_sweater", "module": ugly_sweater,
        "title": "Ugly Sweater Championship",
        "tagline": "Three designers. One judge. Zero taste.",
        "blurb": "Three designers pitch outrageous sweaters at once, Frost scores the ugliness, "
                 "you pick the winner, and it gets knitted onto a corgi, a yeti or a mannequin.",
        "cost": "about 3 cents (1 image, only after you pick)",
        "upload": None,
        "patterns": ["Parallel concept generation", "JoinNode", "LLM judge",
                     "Human-in-the-loop RequestInput", "Nothing spent before you choose"],
        "steps": ["Three designers sketch in parallel", "Frost scores each for ugliness",
                  "You pick a, b or c", "Stitch knits it onto the wearer", "Bow adds the ugliness badge"],
        "fields": [
            {"name": "theme", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
            {"name": "wearer", "label": "Worn by", "type": "select", "options": _opts(ugly_sweater.WEARERS)},
            {"name": "style", "label": "Knit", "type": "select", "options": _opts(ugly_sweater.KNITS)},
            {"name": "absurdity", "label": "Absurdity (1-5)", "type": "number", "default": 4, "min": 1, "max": 5},
            {"name": "department_joke", "label": "Team inside joke", "type": "text", "placeholder": "endless spreadsheets"},
        ],
    },
    {
        "id": "snow_globe", "module": snow_globe,
        "title": "Snow Globe Maker",
        "tagline": "Shake gently. Contents: 100% festive.",
        "blurb": "Put your favorite product (or anything you photograph) in a snow globe with a "
                 "tiny scene, figurines and an engraved rhyme on the base.",
        "cost": "about 3 cents (1 image)",
        "upload": "Attach a photo of a product, a pet or a toy to put in the globe.",
        "patterns": ["Parallel agents feeding one image", "JoinNode", "Reference image"],
        "steps": ["In parallel: Stitch designs the miniature set, Tinsel writes the plaque rhyme",
                  "Stitch makes the globe", "Bow engraves the card"],
        "fields": [
            {"name": "product_id", "label": "Product", "type": "select", "options": ["", *_products()]},
            {"name": "scene", "label": "Inside the globe", "type": "select", "options": _opts(snow_globe.SCENES)},
            {"name": "season", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
            {"name": "who", "label": "Tiny figurines of", "type": "text", "placeholder": "our team in ugly sweaters"},
            {"name": "dedication", "label": "Dedication", "type": "text", "placeholder": "For the IT help desk"},
        ],
    },
    {
        "id": "card_pack", "module": card_pack,
        "title": "Card Pack",
        "tagline": "Rip it open. Pray for Mythic.",
        "blurb": "Open a pack of three Holiday Legends cards straight into your binder: rolled "
                 "rarities (the third is always Rare or better), four rival houses and a flip "
                 "reveal GIF. One daily pack, or boosters any time.",
        "cost": "about 10 cents (3 images)",
        "upload": None,
        "page": "cards.html#packs",
        "patterns": ["Deterministic rolls before any model call", "One structured call writes 3 cards",
                     "Parallel fan-out: 3 portraits", "JoinNode", "Local state: your binder"],
        "steps": ["The workshop desk rolls rarities, houses and archetypes", "Jingle writes all three "
                  "cards in one call", "In parallel: Stitch paints three portraits",
                  "Bow prints the cards, seals the card files and animates the pack"],
        "fields": [
            {"name": "pack", "label": "Pack", "type": "select", "options": ["daily", "booster"]},
            {"name": "collector", "label": "Collector name", "type": "text", "placeholder": "Your name for the binder"},
            {"name": "department", "label": "Department", "type": "text", "placeholder": "Finance"},
            {"name": "art_style", "label": "Art style", "type": "select", "options": _opts(ART_STYLES)},
            {"name": "season", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
        ],
    },
    {
        "id": "snowball_showdown", "module": snowball_showdown,
        "title": "Snowball Showdown",
        "tagline": "Best of three. Bring mittens.",
        "blurb": "Battle a card from your binder against a North Pole Boss or a coworker's traded "
                 "card. You call the stats, the rival's AI coach calls back, Frost commentates, "
                 "and you get a replay GIF. No images, so it costs well under a cent.",
        "cost": "well under 1 cent (text only)",
        "upload": "Attach a card file (PNG from a binder) to play with that card.",
        "page": "cards.html#showdown",
        "patterns": ["Graph loop: a routed back-edge per round", "Human-in-the-loop RequestInput each round",
                     "Agent opponent with structured output", "Deterministic, seeded rules",
                     "Free local replay GIF"],
        "steps": ["The desk deals both cards and the house edge", "Each round: you call a stat, or "
                  "the rival coach does", "Plain Python resolves the round", "Frost commentates",
                  "Scoreboard loops back or ends", "Bow renders the replay and updates your record"],
        "fields": [
            {"name": "card_id", "label": "Your card id (empty: your strongest)", "type": "text", "placeholder": ""},
            {"name": "opponent", "label": "Opponent", "type": "select", "options": ["random", *BOSSES]},
        ],
    },
]

# 24 Days of AI: one preset per door. Kelby's original eight first, then more.
ADVENT = [
    (1, "Design Santa's sneakers", "sneaker_lab", {"product_id": "speedcat", "theme": "christmas", "description": "Santa's race-day Speedcats, built for one very long night"}),
    (2, "Your holiday trading card", "holiday_legends", {}),
    (3, "The worst holiday sneaker", "sneaker_lab", {"description": "the worst possible holiday sneaker: impractical, overdecorated, it jingles", "palette": "disco ball"}),
    (4, "Department ugly sweater", "ugly_sweater", {"absurdity": 5, "department_joke": "our team's favourite inside joke"}),
    (5, "Sneaker from another planet", "multiverse", {"universe": "space"}),
    (6, "Snow globe for your team", "snow_globe", {"scene": "office", "who": "our whole team"}),
    (7, "A running shoe for Rudolph", "sneaker_lab", {"product_id": "rs-x", "description": "a performance running shoe for Rudolph: glowing red toe cap, hoof-friendly fit", "scene": "workshop bench"}),
    (8, "Gingerbread storefront", "multiverse", {"universe": "gingerbread", "brief": "an entire storefront built of candy around the product"}),
    (9, "The Spreadsheet Elf", "holiday_legends", {"archetype": "spreadsheet elf", "department": "Finance"}),
    (10, "Cyberpunk Christmas", "multiverse", {"universe": "cyberpunk"}),
    (11, "A sweater for the office dog", "ugly_sweater", {"wearer": "corgi"}),
    (12, "Lunar New Year drop", "sneaker_lab", {"theme": "lunar new year", "palette": "classic"}),
    (13, "Supply Chain Sorcerer", "holiday_legends", {"archetype": "supply chain sorcerer", "art_style": "comic book"}),
    (14, "Snow globe at the North Pole", "snow_globe", {"scene": "north pole"}),
    (15, "Retro ski lodge sweater", "ugly_sweater", {"style": "chunky knit", "wearer": "yeti"}),
    (16, "Underwater holidays", "multiverse", {"universe": "underwater"}),
    (17, "Open a pixel-art card pack", "card_pack", {"pack": "booster", "art_style": "pixel art"}),
    (18, "A shoe in a snow globe", "sneaker_lab", {"scene": "snow globe", "palette": "frosted"}),
    (19, "16-bit holiday level", "multiverse", {"universe": "retro_game"}),
    (20, "Snowball fight with Krampus", "snowball_showdown", {"opponent": "krampus"}),
    (21, "Winter solstice globe", "snow_globe", {"season": "winter solstice", "scene": "forest"}),
    (22, "Toy workshop", "multiverse", {"universe": "toy_workshop"}),
    (23, "Sequin sweater for a robot", "ugly_sweater", {"style": "sequins", "wearer": "robot"}),
    (24, "New Year's Eve ballroom", "multiverse", {"universe": "art_deco_new_year"}),
]


def public_registry() -> dict:
    return {
        "workflows": [{k: v for k, v in w.items() if k != "module"} for w in WORKFLOWS],
        "advent": [{"day": d, "title": t, "workflow": w, "preset": p} for d, t, w, p in ADVENT],
    }


def builder(workflow_id: str):
    for w in WORKFLOWS:
        if w["id"] == workflow_id:
            return w["module"].build
    raise KeyError(workflow_id)
