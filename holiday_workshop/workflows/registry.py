"""What the web UI shows: workflows, their form fields, presets and the advent calendar.

Plain data, no model calls. Field "options" come from the same dicts the workflows use,
so the UI can never offer something a workflow would reject.
"""
from __future__ import annotations

from ..review import catalog, catalog_image
from ..styles import ART_STYLES, PALETTES, SEASONS
from ..cards.bosses import BOSSES
from ..cards.game import QUIZ
from ..photos import public as photo_slots
from . import (action_figure, card_pack, holiday_comic, holiday_legends, multiverse, nice_list, photo_booth,
               snow_globe, sneaker_lab, snowball_showdown, ugly_sweater)


def _opts(d) -> list[str]:
    return ["surprise", *sorted(d)]


def _products() -> list[str]:
    return [p.product_id for p in catalog().values()]


def _product_field(label: str) -> dict:
    """A product picker: ids as values, product names as labels, packshots in the UI."""
    return {"name": "product_id", "label": label, "type": "select", "options": ["", *_products()],
            "labels": {p.product_id: p.name for p in catalog().values()}, "preview": "product"}


def products() -> list[dict]:
    """The catalog as the web UI shows it, with each packshot's URL when one is available."""
    return [{"id": p.product_id, "name": p.name, "category": p.category, "colorway": p.colorway,
             "image": f"api/catalog/{p.product_id}/image" if catalog_image(p) else None,
             "source_url": p.source_url} for p in catalog().values()]


WORKFLOWS = [
    {
        "id": "sneaker_lab", "module": sneaker_lab,
        "title": "North Pole Design Studio",
        "tagline": "Even Santa needs a performance upgrade.",
        "blurb": "Design a limited-edition holiday sneaker on a real silhouette, then get a mini "
                 "campaign: hero shot, two more colorways, a product name, launch copy and a poster.",
        "cost": "about 10 to 14 cents (3 to 4 images)",
        "upload": "Optional: any shoe to design on, and an inspiration photo to borrow colours from.",
        "photos": photo_slots(sneaker_lab.PHOTO_SLOTS),
        "patterns": ["Reference-image conditioning", "Multimodal review loop (max one revision)",
                     "Parallel fan-out: 2 colorways + copywriter", "JoinNode", "Deterministic poster"],
        "steps": ["Jingle writes the creative brief", "Stitch renders the hero shoe on the reference",
                  "Frost reviews it against the reference (one revision allowed)",
                  "In parallel: two colorway edits and Tinsel's launch copy", "Bow lays out the poster"],
        "fields": [
            _product_field("Silhouette"),
            {"name": "theme", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
            {"name": "palette", "label": "Palette", "type": "select", "options": _opts(PALETTES)},
            {"name": "scene", "label": "Scene", "type": "select", "options": _opts(sneaker_lab.SCENES)},
            {"name": "description", "label": "Your idea", "type": "textarea",
             "placeholder": "Santa's race-day Speedcats with reindeer-grade grip"},
            {"name": "campaign", "label": "Make the campaign poster", "type": "bool", "default": True},
        ],
    },
    {
        "id": "photo_booth", "module": photo_booth,
        "title": "Elf Photo Booth",
        "tagline": "Your photo. Our elves. One festive edit.",
        "blurb": "Upload any photo (your pet, your desk, a team picture, or something you made "
                 "here) and give it a festive edit: Santa hats, snow, gingerbread, a North Pole "
                 "backdrop, or your own words. Add up to two more photos to blend them in.",
        "cost": "about 3 cents per edit (1 image)",
        "upload": "Start with the photo to edit. Add up to two more to blend in (a pet, a person, a hat).",
        "photos": photo_slots(photo_booth.PHOTO_SLOTS),
        "patterns": ["Image editing with Nano Banana", "Multi-image composition",
                     "Labelled reference images", "Keeps the input's aspect ratio",
                     "Multi-turn edits (adk web: send another message)"],
        "steps": ["Jingle turns your request into a precise edit instruction",
                  "Stitch edits the photo, blending in any extra photos",
                  "Bow lays out the before / after page and the wipe GIF"],
        "fields": [
            {"name": "edit", "label": "Festive edit", "type": "select", "options": _opts(photo_booth.EDITS)},
            {"name": "instruction", "label": "Or say it yourself", "type": "textarea",
             "placeholder": "Put my dog in a tiny sleigh on my desk, pulled by staplers"},
        ],
    },
    {
        "id": "holiday_legends", "module": holiday_legends,
        "title": "Make Your Own Card",
        "tagline": "Five questions. One of a kind.",
        "blurb": "Answer a five-question quiz and get your own playable card: your answers pick "
                 "the House and Ability, the workshop rolls Rarity and Rating (with a 1 in 25 lucky "
                 "god roll), and your spirit animal or your own photo is the star.",
        "cost": "about 3 cents (1 image)",
        "upload": "Optional: you, your pet or a toy as the star, a sidekick, and a place as the setting. Photos stay on your machine.",
        "photos": photo_slots(holiday_legends.PHOTO_SLOTS),
        "page": "cards.html#create",
        "patterns": ["Deterministic quiz scoring and RNG before any model call",
                     "Parallel fan-out: portrait | lore", "JoinNode", "Optional multimodal input",
                     "Local state: your binder"],
        "steps": ["The desk scores the quiz and rolls rarity", "Jingle designs your character",
                  "In parallel: Stitch paints the portrait, Tinsel writes the lore",
                  "Bow prints, seals and files the card in your binder"],
        "fields": [
            {"name": "display_name", "label": "Name on the card", "type": "text", "placeholder": "Leave empty for a surprise name"},
            {"name": "department", "label": "Department", "type": "text", "placeholder": "Finance"},
            *[{"name": q["key"], "label": q["question"], "type": "select", "options": ["surprise", *q["options"]]}
              for q in QUIZ],
            {"name": "art_style", "label": "Art style", "type": "select",
             "options": [holiday_legends.SET_STYLE, *_opts(ART_STYLES)]},
        ],
    },
    {
        "id": "multiverse", "module": multiverse,
        "title": "The PUMA Multiverse",
        "tagline": "One product. Twelve universes.",
        "blurb": "Send a product into a gingerbread kingdom, a cyberpunk Christmas, an underwater "
                 "reef or a 16-bit video game, keeping it recognisable.",
        "cost": "about 3 cents (1 image)",
        "upload": "Optional: any product to send through the portal, and a place to rebuild in that universe.",
        "photos": photo_slots(multiverse.PHOTO_SLOTS),
        "patterns": ["Deterministic routing to one of 12 universe directors", "Reference image edit",
                     "Product-fidelity review"],
        "steps": ["The router picks exactly one universe director", "Stitch edits the product into "
                  "the universe", "Frost checks the product still looks like itself"],
        "fields": [
            _product_field("Product"),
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
        "upload": "Optional: you, your pet or a toy to model the winning sweater.",
        "photos": photo_slots(ugly_sweater.PHOTO_SLOTS),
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
        "upload": "Optional: a product for the centre, people or pets as figurines, and a place for the diorama.",
        "photos": photo_slots(snow_globe.PHOTO_SLOTS),
        "patterns": ["Parallel agents feeding one image", "JoinNode", "Reference image"],
        "steps": ["In parallel: Stitch designs the miniature set, Tinsel writes the plaque rhyme",
                  "Stitch makes the globe", "Bow engraves the card"],
        "fields": [
            _product_field("Product"),
            {"name": "scene", "label": "Inside the globe", "type": "select", "options": _opts(snow_globe.SCENES)},
            {"name": "season", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
            {"name": "who", "label": "Tiny figurines of", "type": "text", "placeholder": "our team in ugly sweaters"},
            {"name": "dedication", "label": "Dedication", "type": "text", "placeholder": "For the IT help desk"},
        ],
    },
    {
        "id": "action_figure", "module": action_figure,
        "title": "Holiday Action Figure",
        "tagline": "Collect them all. Batteries not included.",
        "blurb": "Turn yourself, a teammate or your dog into a boxed collectible figure with three "
                 "accessories about the job, a slogan starburst and a back-of-box story.",
        "cost": "about 3 cents (1 image)",
        "upload": "Optional: you, a pet or a toy as the figure, a pet or plush as a sidekick figure, and up to two real objects to shrink into accessories.",
        "photos": photo_slots(action_figure.PHOTO_SLOTS),
        "patterns": ["Parallel fan-out: toy designer | box copywriter", "JoinNode",
                     "Structured outputs into one prompt", "Text in image", "Optional multimodal input"],
        "steps": ["In parallel: Jingle designs the figure and accessories, Tinsel writes the box",
                  "Stitch photographs the boxed figure", "Bow prints the card and the unboxing GIF"],
        "fields": [
            {"name": "figure_name", "label": "Name on the box", "type": "text", "placeholder": "Leave empty for a surprise name"},
            {"name": "job", "label": "Job or team", "type": "text", "placeholder": "IT help desk"},
            {"name": "accessories", "label": "Accessories (up to 3, comma separated)", "type": "tags", "placeholder": "headset, cocoa mug, tiny sneakers"},
            {"name": "flair", "label": "Your flair", "type": "textarea", "placeholder": "light-up reindeer antlers, a cape made of wrapping paper, gold high-tops"},
            {"name": "pose", "label": "Pose", "type": "select", "options": _opts(action_figure.POSES)},
            {"name": "finish", "label": "Figure finish", "type": "select", "options": _opts(action_figure.FINISHES)},
            {"name": "slogan", "label": "Slogan on the box", "type": "text", "placeholder": "Leave empty and Tinsel writes one"},
            {"name": "box_colours", "label": "Box colours (up to 3, comma separated)", "type": "tags", "placeholder": "candy red, mint, gold"},
            {"name": "packaging", "label": "Packaging", "type": "select", "options": _opts(action_figure.PACKAGING)},
            {"name": "season", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
        ],
    },
    {
        "id": "holiday_comic", "module": holiday_comic,
        "title": "Office Holiday Comic",
        "tagline": "Four panels. One very long holiday party.",
        "blurb": "A four-panel comic about your team's holidays: a cartoonist writes the script, "
                 "an art director sets the look, and the model draws and letters the whole page.",
        "cost": "about 3 cents (1 image)",
        "upload": "Optional: up to three photos (colleagues with their OK, pets, toys) drawn as the same characters in every panel.",
        "photos": photo_slots(holiday_comic.PHOTO_SLOTS),
        "patterns": ["Parallel fan-out: writer | look director", "JoinNode",
                     "Structured script into one deterministic prompt", "Text rendering",
                     "Panel-by-panel GIF from one image"],
        "steps": ["In parallel: Tinsel writes four panels, Jingle picks setting and palette",
                  "Stitch draws and letters the 2x2 page", "Bow adds the masthead and the panel GIF"],
        "fields": [
            {"name": "department", "label": "Team", "type": "text", "placeholder": "Footwear design"},
            {"name": "premise", "label": "Story", "type": "select", "options": _opts(holiday_comic.PREMISES)},
            {"name": "style", "label": "Comic style", "type": "select", "options": _opts(holiday_comic.STYLES)},
            {"name": "cast", "label": "Cast", "type": "text", "placeholder": "a sleepy designer, a very organised PM"},
            {"name": "season", "label": "Holiday", "type": "select", "options": _opts(SEASONS)},
        ],
    },
    {
        "id": "nice_list", "module": nice_list,
        "title": "Santa's Gift Check",
        "tagline": "Right kid. Right gift. Checked twice.",
        "blurb": "Tinsel writes a short story about someone's December, Stitch paints it, and the "
                 "Gemini Decisions API reads the story and looks at the picture together: were the "
                 "deeds nice, and does the gift the elves packed match what the story says they "
                 "love? Wrong gift? The elves swap it. Then a certificate, readout and GIFs.",
        "cost": "about 3 cents (1 image; the story and the check are a fraction of a cent)",
        "upload": "Optional: a photo of the star of the story (a kid with their grown-up's OK, you, a pet or a toy). They become the main character of the picture.",
        "photos": photo_slots(nice_list.PHOTO_SLOTS),
        "patterns": ["Story -> picture -> decision: one model's output is the next model's evidence",
                     "Gemini Decisions API: yes/no and pick-one with calibrated probabilities",
                     "One request judges text and an image together",
                     "Probabilities route the graph: redraw, coal, keep or swap the gift",
                     "Few questions, each decidable from the evidence"],
        "steps": ["An elf packs a gift before anyone reads the story",
                  "Tinsel writes the story: what they love, one deed, their wish",
                  "Stitch paints the story's key moment",
                  "Santa's check (Decisions API) reads the story and the picture: nice? picture fits? gift fits? best gift?",
                  "Wrong gift: swap it. Picture misses the story: one redraw",
                  "Bow prints the certificate, readout and Nice-o-Meter GIF"],
        "fields": [
            {"name": "name", "label": "Who is the story about?", "type": "text", "placeholder": "Maya, age 8 (or you, or your dog)"},
            {"name": "about", "label": "A few facts (optional)", "type": "textarea",
             "placeholder": "Loves building snow forts. Shared her sled with the new kid, but also hid her brother's mittens."},
            {"name": "elf_pick", "label": "Gift the elves packed", "type": "select",
             "options": _opts({k: v[0] for k, v in nice_list.GIFTS.items()})},
        ],
    },
    {
        "id": "card_pack", "module": card_pack,
        "title": "Card Pack",
        "tagline": "Rip it open. Pray for the black cat.",
        "blurb": "Spend a ticket to open five Creatures of the North Pole cards, revealed one at a "
                 "time, best last: rarities from Common to Secret, Holo, Gold and Prism foils, Alt "
                 "Art one-offs and condition grades. A pity timer guarantees a Legendary every 10 packs.",
        "cost": "free (1 ticket); about 3 cents on an Alt Art pull",
        "upload": None,
        "page": "cards.html#packs",
        "patterns": ["Deterministic rolls before any model call", "Parallel fan-out: 5 printers",
                     "Conditional paid image (Alt Art only)", "JoinNode", "Local state: your binder"],
        "steps": ["The desk spends a ticket and rolls five cards", "In parallel: five printers "
                  "(only an Alt Art pull paints a picture)", "Bow prints and seals the cards",
                  "Frost hypes the pulls", "Bow animates the pack"],
        "fields": [
            {"name": "collector", "label": "Collector name", "type": "text", "placeholder": "Your name for the binder"},
        ],
    },
    {
        "id": "snowball_showdown", "module": snowball_showdown,
        "title": "Snowball Showdown",
        "tagline": "Three cards each. Bring mittens.",
        "blurb": "A 3 v 3 snowball battle: each turn you throw, use your card's ability or switch, "
                 "and the rival's AI coach answers. Play a wild team, your traded cards or a boss, "
                 "or run the four-boss Gauntlet for Secret cards. No images, well under a cent.",
        "cost": "well under 1 cent (text only)",
        "upload": "Attach a card file (PNG from a binder) to put that card on your team.",
        "page": "cards.html#showdown",
        "patterns": ["Graph loop: a routed back-edge per turn", "Human-in-the-loop RequestInput each turn",
                     "Agent opponent with structured output", "Deterministic, seeded rules",
                     "Branch: Gauntlet gifts between fights", "Free local replay GIF"],
        "steps": ["The desk deals both teams", "Each turn: you pick a move, the rival coach picks one",
                  "Plain Python resolves the turn and loops back", "Gauntlet: pick a gift before the next boss",
                  "Frost wraps up the match", "Bow renders the replay and pays out rewards"],
        "fields": [
            {"name": "mode", "label": "Mode", "type": "select", "options": ["friendly", "gauntlet"]},
            {"name": "opponent", "label": "Opponent (friendly)", "type": "select", "options": ["random", "binder", *BOSSES]},
            {"name": "team", "label": "Your team (card ids, empty: your best 3)", "type": "text", "placeholder": ""},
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
    (9, "The Spreadsheet Elf", "holiday_legends", {"display_name": "The Spreadsheet Elf", "department": "Finance", "q_role": "spots the mistake"}),
    (10, "Cyberpunk Christmas", "multiverse", {"universe": "cyberpunk"}),
    (11, "Your team as a comic strip", "holiday_comic", {"premise": "secret santa chaos", "style": "sunday funnies"}),
    (12, "Lunar New Year drop", "sneaker_lab", {"theme": "lunar new year", "palette": "classic"}),
    (13, "Manga sprint review", "holiday_comic", {"premise": "santa's sprint review", "style": "manga"}),
    (14, "Snow globe at the North Pole", "snow_globe", {"scene": "north pole"}),
    (15, "Boxed action figure", "action_figure", {"packaging": "80s retro"}),
    (16, "Underwater holidays", "multiverse", {"universe": "underwater"}),
    (17, "Open a pack of North Pole creatures", "card_pack", {}),
    (18, "Santa hat for your pet", "photo_booth", {"edit": "santa hat"}),
    (19, "16-bit holiday level", "multiverse", {"universe": "retro_game"}),
    (20, "Snowball fight with Krampus", "snowball_showdown", {"opponent": "krampus"}),
    (21, "Winter solstice globe", "snow_globe", {"season": "winter solstice", "scene": "forest"}),
    (22, "Advent-box action figure", "action_figure", {"packaging": "advent edition", "accessories": ["cocoa mug", "tiny sneakers", "golden ticket"]}),
    (23, "Sequin sweater for a robot", "ugly_sweater", {"style": "sequins", "wearer": "robot"}),
    (24, "New Year's Eve ballroom", "multiverse", {"universe": "art_deco_new_year"}),
]


def public_registry() -> dict:
    return {
        "workflows": [{k: v for k, v in w.items() if k != "module"} for w in WORKFLOWS],
        "products": products(),
        "advent": [{"day": d, "title": t, "workflow": w, "preset": p} for d, t, w, p in ADVENT],
    }


def builder(workflow_id: str):
    for w in WORKFLOWS:
        if w["id"] == workflow_id:
            return w["module"].build
    raise KeyError(workflow_id)
