# Forever Festive: the North Pole Workshop

Festive image-generation workflows built on Google ADK 2.x graph workflows, with a small local
web app to play with them. Pick a door on the 24 Days of AI calendar, fill in a form (or leave
everything on "Surprise me"), and watch Jingle, Stitch, Tinsel, Frost and Bow work through the
graph. Every result is a downloadable card or poster, saved on your own machine.

| North Pole Design Studio | Holiday Trading Cards | The PUMA Multiverse |
|---|---|---|
| ![Design Studio poster](docs/gallery/samples/design-studio-poster.jpg) | ![Trading card](docs/gallery/samples/trading-card.jpg) | ![Multiverse card](docs/gallery/samples/multiverse-card.jpg) |
| **Ugly Sweater Championship** | **Snow Globe Maker** | **Design Studio hero card** |
| ![Ugly sweater card](docs/gallery/samples/ugly-sweater-card.jpg) | ![Snow globe card](docs/gallery/samples/snow-globe-card.jpg) | ![Design Studio card](docs/gallery/samples/design-studio-card.jpg) |

These came from one live run of all five workflows (8 images, about 24 cents). More, including
screenshots of the web app, are in [docs/gallery](docs/gallery/README.md).

## New: Holiday Legends, the card game

![Pack opening](docs/gallery/cards/pack-opening.gif)

Holiday Trading Cards became a collectible card game: open a daily pack, fill your binder,
trade card files with coworkers and settle it in a **Snowball Showdown** against Krampus, Jack
Frost, the Yeti and Befana. Four houses, five rarities with foil finishes, flip reveals and
replay GIFs, all local. Open **🃏 Holiday Legends card game** in the workshop
(`/cards.html`). Rules and ADK patterns: [docs/card-game.md](docs/card-game.md).

| Binder | Showdown |
|---|---|
| ![Binder](docs/gallery/cards/ui-binder.jpg) | ![Showdown replay](docs/gallery/cards/showdown-replay.gif) |

## The workflows

| Workflow | What you get | ADK pattern shown | Images | Image model |
|---|---|---|---|---|
| North Pole Design Studio (`sneaker_lab`) | holiday sneaker on a real silhouette, two more colorways, launch copy, a campaign poster | reference image, multimodal review loop (max one revision), parallel fan-out, `JoinNode` | 3-4 | Nano Banana 2.1 |
| Holiday Trading Cards (`holiday_legends`) | you (or your pet) as a collectible card: archetype like Spreadsheet Elf, stats, lore, random rarity | parallel portrait / stats / lore + `JoinNode`, optional photo | 1 | Nano Banana 2.1 |
| The PUMA Multiverse (`multiverse`) | a product in one of 12 universes (gingerbread, cyberpunk, underwater, 16-bit game...) | deterministic routing to one of 12 directors, image edit, fidelity review | 1 | Nano Banana 2.1 |
| Ugly Sweater Championship (`ugly_sweater`) | three designers pitch, Frost judges, you pick, it gets knitted onto a corgi, yeti or robot | parallel concepts, LLM judge, human-in-the-loop `RequestInput` | 1 | Nano Banana 2.1 |
| Card Pack (`card_pack`) | three Holiday Legends cards into your binder, flip-reveal and pack GIFs | rolls before any model call, one structured call writes 3 cards, parallel image fan-out, `JoinNode` | 3 | Nano Banana 2.1 |
| Snowball Showdown (`snowball_showdown`) | a best-of-three card battle with commentary and a replay GIF | graph loop (routed back-edge), `RequestInput` each round, agent opponent, seeded rules | 0 | none |
| Snow Globe Maker (`snow_globe`) | a product (or your photo) in a snow globe with figurines and an engraved rhyme | parallel agents feeding one image, reference image | 1 | Nano Banana 2.1 |

Variety comes from shared decks in `forever_festive/styles.py` (12 art styles, 8 inclusive
holidays, 8 palettes) plus per-workflow decks (archetypes, universes, wearers, knits, scenes).
"Surprise me" picks are seeded by the session, so every run is different. The 24 advent doors
are presets over these five workflows (`forever_festive/workflows/registry.py`). Text agents use
`gemini-3.1-flash-lite`. All models are env-configurable (`.env.example`, `docs/models-and-cost.md`).

## Quick start (about 2 minutes)

```bash
git clone https://github.com/blackpandachan/adk-holiday && cd adk-holiday
uv sync
cp .env.example .env          # add GEMINI_API_KEY, or use your project's ADC (see the file)
uv run festive-doctor         # checks credentials, model access and the output folder (free)
uv run festive-web            # opens the workshop at http://127.0.0.1:8080
```

Prefer the stock ADK UI? `uv run adk web agents` and pick an app (see below). Both save every
image and card to `out/<workflow>/<session>/`; the web app also has download buttons and a
gallery, and `adk web` has its Artifacts tab.

Using Google Cloud instead of an API key: `gcloud auth application-default login`, then set
`GOOGLE_GENAI_USE_VERTEXAI=true`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION=global`.

### The workshop web app

- **Workshop**: one card per workflow with its pattern and cost.
- **24 Days of AI**: an advent calendar; each door opens a workflow with a preset filled in.
- **Live timeline**: each node shows up as it finishes, with who did it (Jingle designs, Stitch
  paints, Tinsel writes, Frost reviews, Bow assembles) and how long it took.
- **Behind the AI**: the graph's pattern, its steps, the structured output of every node, and
  what the run spent.
- **Your photo**: Design Studio, Trading Cards, Multiverse and Snow Globe accept an optional photo
  (a shoe, a product, your pet or a selfie). It is sent to the model as the reference image and
  saved only in your local output folder.
- **Gallery**: everything you have made on this computer.

It binds to 127.0.0.1 only and has no login: it is meant for one person on their own machine.

### Playing in adk web

Type a description in plain words, or paste a JSON form for more control:

| App | Example message |
|---|---|
| `holiday_legends` | `{"display_name": "Aurora Dash", "archetype": "spreadsheet elf", "department": "Finance"}` |
| `ugly_sweater` | `{"theme": "new year's eve", "absurdity": 5, "wearer": "corgi"}`, then reply `a`, `b`, `c` or `cancel` |
| `sneaker_lab` | `{"product_id": "palermo", "theme": "hanukkah", "palette": "midnight"}` |
| `multiverse` | `{"product_id": "rs-x", "universe": "cyberpunk"}` |
| `snow_globe` | `{"scene": "office", "who": "our team in ugly sweaters", "dedication": "For IT"}` |
| `card_pack` | `{"pack": "booster"}` |
| `snowball_showdown` | `{"opponent": "krampus"}`, then reply `aim`, `speed special`... each round |
| `forever_festive` | any of the above plus `"challenge_id"` |

Attach a photo (paperclip icon) to use your own product or pet as the reference.

### What it costs

About 3 cents per image at public prices; most workflows make one image and the Design Studio
makes three or four. Each session is capped at `FESTIVE_BUDGET_USD` (default $1) and
`FESTIVE_MAX_IMAGES` (default 40); past either cap the workflows stop politely. The Ugly Sweater
spends nothing until you pick. `FESTIVE_FAKE_IMAGES=1` swaps in free placeholder images.

### When something goes wrong

Failures end the run with a plain message instead of a stack trace: a safety block, a model your
credentials can't use (with the setting to change), or a timeout (never auto-retried, since a
timed-out image may still be billed). If Trading Cards can't get a portrait it draws a fallback
avatar. `uv run festive-doctor --ping` makes one tiny text call to prove everything end to end.

### Tests, the live demo and screenshots

```bash
uv run pytest                                   # offline, free (includes the web app)
uv run python scripts/live_demo.py              # all five live, about $0.25
uv sync --group screenshots                     # Playwright, only for screenshots
uv run python scripts/screenshots.py            # drives the web app live, writes docs/gallery/ui
uv run python scripts/screenshots.py --offline  # same, free, with placeholder images
```

## Layout

- `forever_festive/workflows/` the five graphs, the root router and the web registry (advent presets)
- `forever_festive/web/` the local web app (FastAPI + Server-Sent Events, no build step)
- `forever_festive/nodes/paid_image.py` the only code that spends image credits
- `forever_festive/ledger.py` transactional spending ledger (SQLite)
- `forever_festive/images.py` image provider boundary (Gemini, fake)
- `forever_festive/review.py` Frost multimodal reviewer + product catalog
- `forever_festive/render.py` deterministic card and poster rendering (all text drawn here)
- `forever_festive/styles.py` the shared variety decks
- `agents/` `adk web` entry points
- `docs/spike-report.md` what ADK 2.15.1 actually does; `docs/models-and-cost.md` models and cost

## Assumptions to confirm (Kelby's calls)

- **Product references**: `forever_festive/catalog/products.json` is a placeholder list of public
  PUMA silhouettes with no images. Drop approved product images into `FESTIVE_CATALOG_DIR`, or
  attach a photo per run; without either, the product is generated from its text description.
- **Fonts and logos**: none bundled. Cards use Pillow's default font until approved fonts are
  placed in `FESTIVE_FONT_DIR`. No logos are drawn, and every prompt asks for no text or marks.
- **Local only**: people run this on their own machine with their own key or project. There is
  no hosting, SSO, shared gallery or shared ledger.
- **Photos of people**: Trading Cards accepts a selfie as the portrait reference. It never leaves
  the person's machine except as the model request. Switch this off if your privacy team prefers.
- Everything generated is labelled a fictional AI holiday creation; nothing claims to be for sale.
