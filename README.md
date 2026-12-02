# Forever Festive: the PUMA North Pole Workshop

Festive AI image workflows built on Google ADK 2.x graph workflows and Nano Banana 2.1, with a
local web app in the PUMA campaign look. Pick a workflow or a door on the 24 Days of AI calendar,
watch Jingle, Stitch, Tinsel, Frost and Bow work through the graph, and take home a card, a
comic, a poster or a GIF. No key yet? Every workflow has a recorded demo you can replay for free.

![The workshop](docs/gallery/ui/01-workshop.jpg)

| Holiday Trading Cards | Holiday Action Figure | Office Holiday Comic |
|---|---|---|
| ![Trading card](forever_festive/web/static/demos/holiday_legends/card.jpg) | ![Action figure](forever_festive/web/static/demos/action_figure/figure-card.jpg) | ![Comic](forever_festive/web/static/demos/holiday_comic/comic-page.jpg) |
| **North Pole Design Studio** | **Ugly Sweater Championship** | **Snow Globe Maker** |
| ![Design Studio poster](forever_festive/web/static/demos/sneaker_lab/poster.jpg) | ![Ugly sweater](forever_festive/web/static/demos/ugly_sweater/card.jpg) | ![Snow globe](forever_festive/web/static/demos/snow_globe/card.jpg) |

| 360 spin (one image, sliced) | Comic, panel by panel | Unboxing |
|---|---|---|
| ![Spin](forever_festive/web/static/demos/sneaker_lab/spin.gif) | ![Panels](forever_festive/web/static/demos/holiday_comic/panels.gif) | ![Unboxing](forever_festive/web/static/demos/action_figure/unboxing.gif) |

These are the recorded demos: one real run of each workflow on Nano Banana 2.1 (11 images,
about 37 cents), made by `scripts/record_demos.py`. More in [docs/gallery](docs/gallery/README.md);
the art direction is in [docs/art-direction.md](docs/art-direction.md).

## New: your photos, image edits and multi-image composition

| Elf Photo Booth: edit any photo | Your corgi, your office, one trading card | Edit it again |
|---|---|---|
| ![Before and after](docs/gallery/photos/booth-santa-hat-before-after-1.jpg) | ![Corgi card](docs/gallery/photos/legends-corgi-office-card.jpg) | ![Edited again](docs/gallery/photos/booth-santa-hat-again-edit-1.jpg) |

Nano Banana 2 and 2.1 take images as context, so the workshop does too. Every workflow that
makes a picture has photo tiles (the star, a sidekick, a place, a product, an inspiration),
and each photo reaches the model labelled with its job and what to keep, the pattern from
Google's consistent-imagery notebook. The new **Elf Photo Booth** (`photo_booth`) edits your
own photo (Santa hats, snow, gingerbread, a North Pole backdrop, or your own words), blends in
up to two more photos, keeps the photo's shape, and can edit its own result again. Every
result in the workshop has an **Edit in Photo Booth** button. More in
[docs/gallery/photos](docs/gallery/README.md#your-photos-edits-and-composition).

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
| North Pole Design Studio (`sneaker_lab`) | holiday sneaker on a real silhouette, two more colorways, launch copy, a campaign poster | reference image, multimodal review loop (max one revision), parallel fan-out, `JoinNode`, photos: shoe, inspiration | 3-4 | Nano Banana 2.1 |
| Holiday Trading Cards (`holiday_legends`) | you (or your pet) as a collectible card: archetype like Spreadsheet Elf, stats, lore, random rarity | parallel portrait / stats / lore + `JoinNode`, photos: star, sidekick, place | 1 | Nano Banana 2.1 |
| The PUMA Multiverse (`multiverse`) | a product in one of 12 universes (gingerbread, cyberpunk, underwater, 16-bit game...) | deterministic routing to one of 12 directors, image edit, fidelity review, photos: product, place | 1 | Nano Banana 2.1 |
| Ugly Sweater Championship (`ugly_sweater`) | three designers pitch, Frost judges, you pick, it gets knitted onto a corgi, yeti or robot | parallel concepts, LLM judge, human-in-the-loop `RequestInput`, photo: who wears it | 1 | Nano Banana 2.1 |
| Snow Globe Maker (`snow_globe`) | a product (or your photo) in a snow globe with figurines and an engraved rhyme, plus a shake GIF | parallel agents feeding one image, photos: product, figurines, place | 1 | Nano Banana 2.1 |
| Holiday Action Figure (`action_figure`) | you, a teammate or your dog as a boxed 1:12 collectible with three job accessories, plus an unboxing GIF | parallel toy designer and box copywriter, structured outputs into one prompt, text in the image, photos: star, accessory | 1 | Nano Banana 2.1 |
| Office Holiday Comic (`holiday_comic`) | a four-panel comic about your team, lettered by the model, plus a panel-by-panel GIF | parallel writer and look director, structured script into one deterministic prompt, text rendering, photos: up to 3 cast members | 1 | Nano Banana 2.1 |
| Elf Photo Booth (`photo_booth`) | your photo with a festive edit (preset or your words), other photos blended in, a before/after page and a wipe GIF; edit again as often as you like | image editing, multi-image composition, labelled references, multi-turn edits in `adk web` | 1 per edit | Nano Banana 2.1 |
| Card Pack (`card_pack`) | three Holiday Legends cards into your binder, flip-reveal and pack GIFs | rolls before any model call, one structured call writes 3 cards, parallel image fan-out, `JoinNode` | 3 | Nano Banana 2.1 |
| Snowball Showdown (`snowball_showdown`) | a best-of-three card battle with commentary and a replay GIF | graph loop (routed back-edge), `RequestInput` each round, agent opponent, seeded rules | 0 | none |

Variety comes from shared decks in `forever_festive/styles.py` (12 art styles, 8 inclusive
holidays, 8 palettes) plus per-workflow decks (archetypes, universes, wearers, knits, scenes).
"Surprise me" picks are seeded by the session, so every run is different. The 24 advent doors
are presets over these workflows (`forever_festive/workflows/registry.py`). Text agents use
`gemini-3.1-flash-lite`. All models are env-configurable (`.env.example`, `docs/models-and-cost.md`).

## Quick start (about 2 minutes)

```bash
git clone https://github.com/blackpandachan/adk-holiday && cd adk-holiday
uv sync
cp .env.example .env          # add GEMINI_API_KEY, or use your project's ADC (see the file)
uv run festive-doctor         # checks credentials, model access and the output folder (free)
uv run festive-web            # opens the workshop at http://127.0.0.1:8080
```

Prefer the stock ADK UI? `uv run adk web agents` from the repo root and pick an app (see below). Both save every
image and card to `out/<workflow>/<session>/`; the web app also has download buttons and a
gallery, and `adk web` has its Artifacts tab.

Using Google Cloud instead of an API key: `gcloud auth application-default login`, then set
`GOOGLE_GENAI_USE_VERTEXAI=true`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION=global`.

### The workshop web app

- **Workshop**: one card per workflow with its pattern and cost, a **Make one** button and a
  **Demo** button that replays a recorded run (no key, nothing billed).
- **24 Days of AI**: an advent calendar; each door opens a workflow with a preset filled in.
- **Live timeline**: each node shows up as it finishes, with who did it (Jingle designs, Stitch
  paints, Tinsel writes, Frost reviews, Bow assembles) and how long it took.
- **The agent graph**: each workflow's real ADK graph (read from `Workflow.graph`), drawn above the
  timeline. Nodes light up as they finish; parallel fan-outs, joins, routes and the review loop
  (dashed) are all visible.
- **Presenter tour**: one button (or `#tour`) plays every recorded demo back to back with the
  graph lighting up. Arrow keys step, space pauses, Esc ends. Made for showing the kit to a room.
- **Help**: a ? tip on every form field, and a Help & FAQ tab (`#help`) that explains each pane,
  the elves, costs, files, photos and how to open a run in `adk web`.
- **Behind the AI**: the graph's pattern, its steps, the structured output of every node, and
  what the run spent.
- **Runs & traces**: every run on your computer, replayable with its full trace. Each run is also
  a real ADK session: the page shows the `adk web` command that opens the same sessions in ADK's
  dev UI (events, state, graph and artifacts), and each saved run links straight to its session
  there (`/dev-ui/?app=…&session=…`).
- **Your photos**: one optional tile per image the workflow can use (the star, a sidekick, a
  place, a product, figurines, cast members...). Each is sent to the model labelled with its job
  and saved only in your local output folder. **Elf Photo Booth** edits a photo, and every result
  has an **Edit in Photo Booth** button to keep refining it.
- **Gallery**: everything you have made on this computer.
- **Card game**: the Holiday Legends binder, packs and Snowball Showdown (`/cards.html`).
- Deep links: `#w/holiday_comic` opens a workflow, `#demo/action_figure` plays its demo,
  `#day-11` opens a door.

It binds to 127.0.0.1 only and has no login: it is meant for one person on their own machine.

### Playing in adk web

`agents/` follows ADK's project layout: one folder per app, each with `__init__.py`
(`from . import agent`) and `agent.py` exporting `app` (an `App` with resumability on, which
`adk web` prefers) and `root_agent`. The folder name, the `App` name and the session `app_name`
all match. `adk web` puts `agents/` first on `sys.path`, so an agent folder must never share a
name with an importable package (that is why the all-in-one router is `north_pole`, not
`forever_festive`); `tests/test_root.py` loads every app the way `adk web` does to catch that.
`.env` in the repo root is found by ADK walking up from each agent folder.

Type a description in plain words, or paste a JSON form for more control:

| App | Example message |
|---|---|
| `holiday_legends` | `{"display_name": "Aurora Dash", "archetype": "spreadsheet elf", "department": "Finance"}` |
| `ugly_sweater` | `{"theme": "new year's eve", "absurdity": 5, "wearer": "corgi"}`, then reply `a`, `b`, `c` or `cancel` |
| `sneaker_lab` | `{"product_id": "palermo", "theme": "hanukkah", "palette": "midnight"}` |
| `multiverse` | `{"product_id": "rs-x", "universe": "cyberpunk"}` |
| `snow_globe` | `{"scene": "office", "who": "our team in ugly sweaters", "dedication": "For IT"}` |
| `action_figure` | `{"figure_name": "Captain Cocoa", "job": "IT help desk", "packaging": "80s retro"}` |
| `holiday_comic` | `{"department": "Finance", "premise": "secret santa chaos", "style": "manga"}` |
| `card_pack` | `{"pack": "booster"}` |
| `snowball_showdown` | `{"opponent": "krampus"}`, then reply `aim`, `speed special`... each round |
| `photo_booth` | attach a photo and type `give everyone a santa hat`; then send `now make it snow` to edit the result again |
| `north_pole` | any of the above plus `"challenge_id"` (text only: open a workflow's own app to attach photos) |

Attach photos with the paperclip. They fill the workflow's photo slots in order (for
`holiday_legends`: star, sidekick, place). To pick slots, name them in the JSON:
`{"archetype": "spreadsheet elf", "photos": ["star", "place"]}` with two images attached.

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

### Tests, demos and screenshots

```bash
uv run pytest                                   # offline, free (includes the web app)
uv run pytest -m live tests/live                # every workflow live, nothing faked (~$1.20, ~15 min)
uv run python scripts/live_demo.py              # the original five live, about $0.25
uv run python scripts/record_demos.py           # re-record every demo replay, about $0.45
uv run python scripts/photo_samples.py          # photo edits and compositions, about $0.20
uv sync --group screenshots                     # Playwright, only for screenshots
uv run python scripts/screenshots.py            # replays the demos, writes docs/gallery/ui (free)
```

The offline suite stubs the models. The **live suite** (`tests/live`, opt-in with `-m live`) stubs
nothing: it runs every workflow against real Gemini on both surfaces. In the workshop web app,
Playwright clicks the real buttons (form fields, photo tiles, the Ugly Sweater pick, Photo Booth
"Edit this again", the card game's pack, showdown and trade), then checks that every result image
loads, every download button serves a real image, the trace and graph fill in and the spend line
names a real model. Demo replays, all 24 advent doors, Runs & traces, the Gallery and the presenter
tour are checked too, and a web run is opened in the real ADK dev UI. In `adk web`, it starts the
dev server and sends each app what its UI sends (text, attached photos, typed answers to a pause,
multi-turn Photo Booth edits, the `north_pole` router). Where a photo goes in, `gemini-3.1-flash-lite`
looks at the result and confirms the corgi or the office actually made it into the picture. Every
image lands in `out/live/<timestamp>/` with a `report.json`. `-k photo_booth` runs one workflow on
both surfaces; `FESTIVE_LIVE_DRY=1` checks the suite itself on placeholder images for a few cents.

## Layout

- `forever_festive/workflows/` one graph per workflow, the root router and the web registry (advent presets)
- `forever_festive/web/` the local web app (FastAPI + Server-Sent Events, no build step); `static/demos/` holds the recorded demo runs
- `forever_festive/nodes/paid_image.py` the only code that spends image credits
- `forever_festive/ledger.py` transactional spending ledger (SQLite)
- `forever_festive/images.py` image provider boundary (Gemini, fake); labels each input image by position
- `forever_festive/photos.py` photo slots (star, place, product...), upload parsing and labelled references
- `forever_festive/review.py` Frost multimodal reviewer + product catalog
- `forever_festive/catalog/` the 18 PUMA products (`products.json`) and their packshots (`images/`)
- `forever_festive/render.py` deterministic card, poster and page rendering; `motion.py` the free GIFs
- `forever_festive/art_direction.py` the house look every prompt follows; `fonts/` and `brand/` the bundled type and PUMA wordmark
- `forever_festive/styles.py` the shared variety decks
- `forever_festive/web/static/help.js` the hover tips for form fields (add a key when you add a field)
- `scripts/rebuild_demo_gifs.py` redraws the demo GIFs from their stills after changing `motion.py` (free)
- `agents/` one ADK app per workflow (`app` and `root_agent` in each `agent.py`) for `adk web`, plus `north_pole` for all of them behind one router
- `docs/spike-report.md` what ADK 2.15.1 actually does; `docs/models-and-cost.md` models and cost

## Assumptions to confirm (Kelby's calls)

- **Product references**: `forever_festive/catalog/products.json` lists 18 real PUMA products
  from us.puma.com (lifestyle, running, football, basketball and a winter boot), each with its
  side-view packshot in `forever_festive/catalog/images/` (640 px JPEGs, about 460 KB in all), so
  every clone has working references. These are puma.com images for internal use by PUMA
  colleagues. Point `FESTIVE_CATALOG_DIR` at another folder of approved images to swap them, or
  attach a photo per run. `scripts/fetch_catalog.py` refreshes names, colorways and packshots.
- **Fonts and logos**: open-licence stand-ins are bundled (Anton, Barlow; SIL OFL). PUMA's
  licensed fonts can be dropped into `FESTIVE_FONT_DIR`. The PUMA wordmark is drawn on cards and in
  the web app because this kit is internal only (see `forever_festive/brand/README.md`); image
  prompts still ask for unbranded products so the model never invents garbled marks.
- **Local only**: people run this on their own machine with their own key or project. There is
  no hosting, SSO, shared gallery or shared ledger.
- **Photos of people**: Trading Cards, Action Figure, Ugly Sweater, Comic and Photo Booth accept
  selfies or colleagues' photos (with their OK). They never leave the person's machine except as
  the model request. Remove the slots in `PHOTO_SLOTS` if your privacy team prefers.
- Everything generated is labelled a fictional AI holiday creation; nothing claims to be for sale.
