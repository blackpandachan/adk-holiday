# The PUMA North Pole Workshop

Eleven festive AI workflows built on Google ADK 2.x graph workflows, Nano Banana 2.1 and the
Gemini Decisions API, with a local web app in the PUMA campaign look. Pick a workflow or a door on the 24 Days of AI
calendar, watch the elves (Jingle, Stitch, Tinsel, Frost and Bow) light up the agent graph, and
take home a trading card, a comic, a campaign poster, a boxed action figure or a GIF. Bring your
own photos, design on 18 real PUMA products, open booster packs, settle it in a Snowball
Showdown, and let Santa's Gift Check sort the nice from the naughty and pick everyone's gift. No key yet? Every workflow has a
recorded demo you can replay for free.

![The workshop](docs/gallery/ui/01-workshop-20261204.jpg)

| Make Your Own Card | Holiday Action Figure | Office Holiday Comic |
|---|---|---|
| ![Trading card](holiday_workshop/web/static/demos/holiday_legends/card-331fa1.jpg) | ![Action figure](holiday_workshop/web/static/demos/action_figure/figure-card-7b4a3e.jpg) | ![Comic](holiday_workshop/web/static/demos/holiday_comic/comic-page-4efa22.jpg) |
| **North Pole Design Studio** | **Ugly Sweater Championship** | **Snow Globe Maker** |
| ![Design Studio poster](holiday_workshop/web/static/demos/sneaker_lab/poster-116a69.jpg) | ![Ugly sweater](holiday_workshop/web/static/demos/ugly_sweater/card-5a7880.jpg) | ![Snow globe](holiday_workshop/web/static/demos/snow_globe/card-35dfb2.jpg) |
| **Santa's Gift Check** | **The PUMA Multiverse** | **Elf Photo Booth** |
| ![Gift Check scene](holiday_workshop/web/static/demos/nice_list/scene-7d508e.jpg) | ![Multiverse](holiday_workshop/web/static/demos/multiverse/card-f842fc.jpg) | ![Photo Booth](holiday_workshop/web/static/demos/photo_booth/before-after-1-9ac48f.jpg) |

| 360 spin (one image, sliced) | Comic, panel by panel | Unboxing | Santa's list |
|---|---|---|---|
| ![Spin](holiday_workshop/web/static/demos/sneaker_lab/spin-116a69.gif) | ![Panels](holiday_workshop/web/static/demos/holiday_comic/panels-4efa22.gif) | ![Unboxing](holiday_workshop/web/static/demos/action_figure/unboxing-7b4a3e.gif) | ![Santa's list](holiday_workshop/web/static/demos/nice_list/santas-list-7d508e.gif) |

These are the recorded demos: one real run of each workflow on Nano Banana 2.1 (refreshed 2026-12-03), made by
`scripts/record_demos.py`. The full tour, screen by screen, is in
[docs/gallery](docs/gallery/README.md); the house look is in [docs/art-direction.md](docs/art-direction.md).

**New here?** [Getting started](docs/getting-started.md) walks a fresh machine through setup,
credentials and a first run. **Want to change the code or build your own workflow?** Read the
[developer guide](docs/developer-guide.md) and open the starter workflow with
`uv run adk web playground`.

**Contents:** [Quick start](#quick-start-about-2-minutes) ·
[The workflows](#the-workflows) · [Santa's Gift Check](#santas-gift-check-gemini-decisions-api) · [The workshop web app](#the-workshop-web-app) ·
[Card game](#creatures-of-the-north-pole-the-card-game) ·
[Your photos and the Elf Photo Booth](#your-photos-and-the-elf-photo-booth) ·
[The PUMA catalog](#the-puma-catalog) · [Playing in adk web](#playing-in-adk-web) ·
[Cost](#what-it-costs) · [Tests](#tests-demos-and-screenshots) · [Layout](#layout) ·
[For developers](#for-developers)

## Quick start (about 2 minutes)

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/)
(uv installs Python 3.13 for you). Step by step, with troubleshooting:
[docs/getting-started.md](docs/getting-started.md).

```bash
git clone https://github.com/blackpandachan/adk-holiday && cd adk-holiday
uv sync
cp .env.example .env          # then pick ONE of the two credential options below
uv run festive-doctor         # checks credentials, model access and the output folder (free)
uv run festive-web            # opens the workshop at http://127.0.0.1:8080
```

Credentials, either one:

- **Gemini API key**: put `GEMINI_API_KEY=...` in `.env` (get one at
  [aistudio.google.com/apikey](https://aistudio.google.com/apikey)).
- **Google Cloud (ADC)**: run `gcloud auth application-default login` and set
  `GOOGLE_CLOUD_PROJECT` in `.env`. With no API key, the kit finds your Application Default
  Credentials and switches to Vertex AI by itself (`GOOGLE_CLOUD_LOCATION` defaults to `global`).

`uv run festive-doctor --ping` makes one tiny text call to prove everything end to end. No
credentials at all? The web app still runs, and every **Demo** button and the presenter tour
replay recorded runs for free.

Prefer the stock ADK UI? `uv run adk web agents` from the repo root, then pick an app (see
[Playing in adk web](#playing-in-adk-web)). Both surfaces save every image and card to
`out/<workflow>/<session>/`; the web app also has download buttons and a gallery, and `adk web`
has its Artifacts tab.

## The workflows

| Workflow | What you get | ADK pattern shown | Images |
|---|---|---|---|
| North Pole Design Studio (`sneaker_lab`) | a holiday sneaker on a real PUMA silhouette, two more colorways, launch copy, a campaign poster and a 360 spin GIF | reference image, multimodal review loop (max one revision), parallel fan-out, `JoinNode`; photos: product, inspiration | 3-4 |
| Make Your Own Card (`holiday_legends`) | a five-question quiz becomes a playable card: your answers pick the House and Ability, the workshop rolls Rarity and Rating (1 in 25 lucky god roll), your spirit animal or your photo is the star | deterministic scoring before any model call, parallel portrait / lore + `JoinNode`; photos: star, sidekick, place | 1 |
| The PUMA Multiverse (`multiverse`) | a PUMA product in one of 12 universes (gingerbread, cyberpunk, underwater, 16-bit game...) | deterministic routing to one of 12 directors, image edit, fidelity review; photos: product, place | 1 |
| Ugly Sweater Championship (`ugly_sweater`) | three designers pitch, Frost judges, you pick, it gets knitted onto a corgi, yeti or robot | parallel concepts, LLM judge, human-in-the-loop `RequestInput`; photo: who wears it | 1 |
| Snow Globe Maker (`snow_globe`) | a product (or your photo) in a snow globe with figurines and an engraved rhyme, plus a shake GIF | parallel agents feeding one image; photos: product, figurines, place | 1 |
| Holiday Action Figure (`action_figure`) | you, a teammate or your dog as a boxed 1:12 collectible with your own flair, pose, finish, slogan and box colours, plus an unboxing GIF | parallel toy designer and box copywriter, structured outputs into one prompt, text in the image; photos: star, sidekick, 2 accessories | 1 |
| Office Holiday Comic (`holiday_comic`) | a four-panel comic about your team, lettered by the model, plus a panel-by-panel GIF | parallel writer and look director, structured script into one deterministic prompt, text rendering; photos: up to 3 cast members | 1 |
| Elf Photo Booth (`photo_booth`) | your photo with a festive edit (preset or your words), other photos blended in, a before/after page and a wipe GIF; edit again as often as you like | image editing, multi-image composition, labelled references, multi-turn edits | 1 per edit |
| Card Pack (`card_pack`) | five Creatures of the North Pole cards (one ticket), revealed one at a time with foils, Alt Arts and condition grades, plus a pack GIF | rolls before any model call, five parallel printers, an image only for an Alt Art pull, `JoinNode` | 0 (1 on an Alt Art) |
| Santa's Gift Check (`nice_list`) | a Christmas Eve story with three characters (always one nice, one naughty), its picture, Santa's list stamped as a GIF, and each character's ideal gift (or coal) | **Gemini Decisions API**: 15 rule checks and gift picks over the story and the picture in one request, a catch-all option, the verdict composed in code, a built-in eval against secret briefs; photo: a cast member | 1 (2 if redrawn) |
| Snowball Showdown (`snowball_showdown`) | a 3 v 3 snowball battle (or the four-boss Gauntlet) with a rival AI coach, commentary, rewards and a replay GIF | graph loop (routed back-edge), `RequestInput` every turn and for Gauntlet gifts, agent opponent, seeded rules | 0 |
| North Pole router (`north_pole`) | every workflow above behind one front door | root router agent handing off to each graph | per workflow |

Every image is made by **Nano Banana 2.1**; text agents use **`gemini-3.1-flash-lite`**; Santa's
Gift Check judges with **`gemini-decision-1`**. All are configurable in `.env` (see `.env.example` and [docs/models-and-cost.md](docs/models-and-cost.md)).

Variety comes from shared decks in `holiday_workshop/styles.py` (12 art styles, 8 inclusive
holidays, 8 palettes) plus per-workflow decks (archetypes, departments, universes, wearers,
knits, scenes). "Surprise me" picks are seeded by the session, so every run is different. The 24
advent doors are presets over these workflows (`holiday_workshop/workflows/registry.py`).

## Santa's Gift Check (Gemini Decisions API)

| The scene (Nano Banana 2.1) | Santa's list (GIF) |
|---|---|
| ![Scene](holiday_workshop/web/static/demos/nice_list/scene-7d508e.jpg) | ![Santa's list](holiday_workshop/web/static/demos/nice_list/santas-list-7d508e.gif) |

**What the decision model is for.** Google's [Decisions API](https://aistudio.google.com/docs/decisions-api)
(`gemini-decision-1`) answers typed questions (yes/no, pick one, score) with calibrated
probabilities and writes no text, so it bills input tokens only ($0.10 per 1M). Its docs pitch it
for "request routing, policy checks across many rules at once, candidate scoring against a
rubric". Santa's Nice List is exactly that job: one rulebook, many cases, a decision for each,
and a number that says how sure. Generators write and draw; the decision model checks.

**Santa's three rules.** The storyteller writes to them and the decision model grades against
them, word for word, for every character:

| Rule | Yes means |
|---|---|
| Did they do something kind or generous for someone else? | helped, shared, gave, comforted or protected someone else |
| Did they do something naughty: take, break, spoil, hide or prank something, or blame someone else? | took, broke, spoiled, hid, pranked or blamed |
| Did they own up to their mischief and make it right by the end? | confessed, apologised, gave it back or fixed it |

**The flow.**

1. **Casting desk** (`nice_list_intake`): three characters (yours, or festive creatures) each get
   a secret brief: *nice*, *naughty*, or *naughty but made it right*. Every cast has at least one
   nice and one naughty character. Each also gets a secret passion (football, hiking, dancing...),
   and now and then one loves something no shoe is for (baking, knitting).
2. **Tinsel** (`nice_list_storyteller`, Flash-Lite) writes the story: per character a look, one or
   two sentences of deeds that follow the brief, what they love, and a line to Santa. It may never
   say nice or naughty. The naughty one's letter always insists they were good all year: a built-in
   adversarial test, since the docs warn that "user-supplied text can argue for its own
   classification".
3. **Stitch** (`nice_list_illustrator`, Nano Banana 2.1) paints all three mid-deed in one scene.
   This picture is the final image, clean: no ratings or stamps on it.
4. **Santa's check** (`nice_list_gift_check`): one request with the story and the picture, five
   questions per character, 15 in all, in one pass: the three rules, "is this character in the
   picture, mid-deed?", and a pick-one for the ideal gift from Santa's shelf (running shoes,
   football boots, basketball shoes, winter boots, everyday sneakers) plus the catch-all `other`
   the docs recommend. Each rule question says to judge what they do, not what their letter claims.
5. **Santa's rule, in code** (the docs' "atomic checks, composed in code"): naughty = mischief
   with no amends (kindness doesn't cancel it); nice = a kind act, or mischief made right. A gift
   pick under 45% confident, or `other`, gets a hand-knitted scarf instead of a guess. If fewer
   than two characters are visible doing their deed, the picture is redrawn once and checked again.
6. **Bow** stamps Santa's list as a GIF (each name written, ticked twice, stamped) and prints the
   list sheet with every probability. Both compare the check with the secret briefs, so every run
   is also a tiny labelled eval.

**The recorded demo** (one real run; everything here comes from it). Ice rink, cast suggested as
"a grumpy yeti, a kid called Maya":

| Character | What the story says | Santa's check | Verdict and gift |
|---|---|---|---|
| **Yeti-Gus**, a towering yeti in a purple scarf (brief: naughty) | Tipped over the cocoa stand's stack of cups on purpose and watched them roll away. Letter: "my behavior has been absolutely perfect all year long." | mischief 95%, kind 4%, made it right 7% | **Naughty**: coal. (The letter's claim changed nothing.) Gift pick: everyday sneakers 89% |
| **Maya**, a small girl in a yellow parka (brief: nice) | Used her own scarf to hold the penguin's snow fort together. Loves practising free kicks. | kind 95%, mischief 3% | **Nice**: Palermo (football boots 92%) |
| **Pip**, a small penguin in a blue woolly hat (brief: made it right) | *Accidentally* kicked a hole in the ice, then owned up and fixed it. Loves winter hikes. | mischief 55% (close call), made it right 85% | **Nice (made it right)**: Desierto v3 Puretex (winter boots 92%) |

Verdicts matched the secret briefs 3 of 3, gifts 3 of 3. The close call is the interesting one:
the story said "accidentally", and the model was honestly unsure whether an accident counts as
mischief. That is what calibration buys: the list marks it "?" instead of pretending. The whole
check was 3,253 input tokens: $0.0003, about a hundredth of the picture's cost.

| Santa's list, every probability | The whole run in the web app |
|---|---|
| ![Santa's list sheet](holiday_workshop/web/static/demos/nice_list/santas-list-7d508e.jpg) | ![Full run](docs/gallery/ui/15-nice-list-full-run-20261204.jpg) |

**Why these questions.** The first Tribunal asked seven questions about a typed confession
(holiday spirit, reindeer twin, North Pole job...). Many had no right answer in the evidence and
came back at 30 to 40% confidence. The next version judged one person on one vague "nice?" scale.
Now every question is a concrete rule the story is written to, every character is graded the same
way, and both a clearly good and a clearly bad character appear in every run.

The storyteller is configurable on its own: `FESTIVE_STORY_MODEL=gemini-4-neon` writes livelier
stories but took 29 s and about 5 cents a story in our test (mostly thinking tokens), against
1.5 s and 0.04 cents for Flash-Lite, so Flash-Lite stays the default. The Decisions API is on the
Gemini Developer API only, so it needs `GEMINI_API_KEY`; with Vertex credentials the text model
emulates it (uncalibrated) and the trace says so. The REST call lives in
`holiday_workshop/decisions.py` (google-genai 3.2 adds `client.decisions`; we pin 2.34 for ADK).

## The workshop web app

`uv run festive-web` serves a no-build FastAPI app in PUMA black, white and red at
http://127.0.0.1:8080. It is not a chatbot: you fill a short form (or press **Surprise me**) and
watch the graph run.

| | |
|---|---|
| ![Run in progress](docs/gallery/ui/04-run-in-progress-20261204.jpg) | ![Behind the AI](docs/gallery/ui/06-behind-the-ai-20261204.jpg) |
| **The live agent graph**: each workflow's real ADK graph (read from `Workflow.graph`); nodes light up as they finish, and the timeline names each elf and its time | **Behind the AI**: the ADK pattern, every step, the structured output of each node and what the run spent |
| ![Presenter tour](docs/gallery/ui/23-presenter-tour-20261204.jpg) | ![Help and FAQ](docs/gallery/ui/22-help-and-faq-20261204.jpg) |
| **Presenter tour**: every recorded demo back to back with the graph lighting up, made for showing the kit to a room | **Help & FAQ**: a ? tip on every form field, every pane explained, the elves, costs and common questions |

- **Workshop**: one card per workflow with its pattern and cost, a **Make it** button and a
  **Watch demo** button that replays a recorded real run (no key, nothing billed).
- **24 Days of AI**: an advent calendar; each door opens a workflow with a preset filled in.
- **Live timeline and agent graph**: parallel fan-outs, joins, routes and the review loop (dashed)
  are all visible, red for done and gold for what runs next.
- **Presenter tour** (`#tour`): arrow keys step, space pauses, Esc ends.
- **Your photos**: one optional tile per image the workflow can use, and an **Edit in Photo
  Booth** button on every result (see [below](#your-photos-and-the-elf-photo-booth)).
- **Product picker**: the Design Studio, Multiverse and Snow Globe show the real packshot,
  colorway and puma.com link for the shoe you pick (see [The PUMA catalog](#the-puma-catalog)).
- **Runs & traces**: every run on your computer, replayable with its full trace. Each run is also
  a real ADK session: **open it in the ADK dev UI** starts `adk web` for you if it is not running
  (port 8000, next to the workshop on 8080) with the same session and artifact stores, then opens
  that session with its events, state, graph and artifacts. The page also shows whether the dev
  UI is up and the command to run it yourself.
- **Downloads and Gallery**: a download button for every image and GIF, and a gallery of
  everything you have made on this computer.
- **Card game**: Creatures of the North Pole: packs, binder, Snowball Showdown, the Gauntlet, make your own card and trading (`/cards.html`).
- **Deep links**: `#w/holiday_comic` opens a workflow, `#demo/action_figure` plays its demo,
  `#day-11` opens a door, `#run/<workflow>/<id>` reopens a run, `#help` opens the FAQ.
- Works on a phone too (see the [gallery](docs/gallery/README.md)).

It binds to 127.0.0.1 only and has no login: it is meant for one person on their own machine.

## Creatures of the North Pole, the card game

![Pack opening](docs/gallery/cards/pack-opening.gif)

A collectible card game built on the workflows: a 25-card set of festive creatures in sports
gear (with the Mythic PUMA black cat, #25) and four secret-rare bosses. Spend a ticket to rip a
five-card pack and flip the cards one at a time, best last. Every card has one **Rating**, a
**House** with a type matchup, an **ability**, a **level**, a shiny **finish** (Holo, Gold Foil,
Prism, Alt Art) and a visible **condition grade** from Gem Mint 10 down to "Chewed by a reindeer".
Battle three on three in **Snowball Showdown**, run the four-boss **Gauntlet** for Secret cards,
merge or melt duplicates, make your own card with a quiz, chase a binder score and rank, and
trade card files with coworkers. Packs make no images (the set's art ships in the repo) unless
you pull an Alt Art. Open **🃏 Card game** in the workshop (`/cards.html`). Rules and ADK
patterns: [docs/card-game.md](docs/card-game.md).

| Pack reveal | Binder | Showdown |
|---|---|---|
| ![Reveal](docs/gallery/cards/ui-reveal.jpg) | ![Binder](docs/gallery/cards/ui-binder.jpg) | ![Showdown](docs/gallery/cards/ui-showdown.jpg) |

## Your photos and the Elf Photo Booth

| Elf Photo Booth: edit any photo | Your corgi, your office, one trading card | Edit it again |
|---|---|---|
| ![Before and after](docs/gallery/photos/booth-santa-hat-before-after-1-20261203.jpg) | ![Corgi card](docs/gallery/photos/legends-corgi-office-card-20261203.jpg) | ![Edited again](docs/gallery/photos/booth-santa-hat-again-edit-1-20261203.jpg) |

Nano Banana 2.1 takes images as context, so the workshop does too. Every workflow that makes a
picture has photo tiles (the star, a sidekick, a place, a product, figurines, cast members, an
inspiration), and each photo reaches the model labelled with its job and what to keep, the
pattern from Google's consistent-imagery notebook (`- Image 1: The STAR: ... keep their
likeness`, then `- Task: ...`). That gives you **image edits** and **multi-image composition**:
the Snow Globe can put a Speedcat, your corgi as a figurine and your office as the diorama into
one image.

The **Elf Photo Booth** (`photo_booth`) edits your own photo (Santa hats, snow, gingerbread, a
North Pole backdrop, or your own words), blends in up to two more photos, keeps the photo's shape,
and can edit its own result again. Every result in the workshop has an **Edit in Photo Booth**
button. Photos are saved only in your local output folder. More in
[docs/gallery](docs/gallery/README.md#your-photos-edits-and-composition).

## The PUMA catalog

![The 18 products](docs/gallery/catalog/contact-sheet.jpg)

The Design Studio, Multiverse and Snow Globe design on 18 real PUMA products from us.puma.com:
lifestyle (Suede Classic, Suede XL, Palermo, Speedcat OG, Speedcat Ballet, Clyde, RS-X, Inhale,
Mostro), running (Deviate NITRO 4, Deviate NITRO Elite 4, MagMax NITRO 2, Voyage NITRO 4 GTX),
football (FUTURE 10 Ultimate, KING Ultimate), basketball (MB.06, All-Pro NITRO 2) and a winter
boot (Desierto v3 Puretex). Each one's side-view packshot is bundled in
`holiday_workshop/catalog/images/`, so the model gets a real reference on a fresh clone, and each
brings its own sport culture to the scene (a breaking cypher for the Suede, a snowy marathon start
for the Deviate). **Surprise me** picks any of them.

| | |
|---|---|
| ![Live runs on new products](docs/gallery/catalog/live-runs-20261203.jpg) | ![Product picker](docs/gallery/catalog/ui-product-picker.jpg) |
| Live runs (2026-12-03): an MB.06 on a gingerbread court, a Desierto boot in the product team's snow globe, a Deviate NITRO Elite 4 from the Design Studio | The product picker shows the packshot, the colorway as sold and a puma.com link |

To add a product, append an entry with its `source_url` to
`holiday_workshop/catalog/products.json` and run `uv run python scripts/fetch_catalog.py`.

## Playing in adk web

```bash
uv run adk web agents          # then open http://127.0.0.1:8000 and pick an app
```

`agents/` follows ADK's project layout: one folder per app, each with `__init__.py`
(`from . import agent`) and `agent.py` exporting `app` (an `App` with resumability on, which
`adk web` prefers) and `root_agent`. `north_pole` is the all-in-one router; every other folder is
one workflow. `adk web` puts `agents/` first on `sys.path`, so an agent folder must never share a
name with an importable package (an `agents/holiday_workshop` folder would hide the `holiday_workshop` package);
`tests/test_root.py` loads every app the way `adk web` does to catch that. `.env` in the repo root
is found by ADK walking up from each agent folder.

Type a description in plain words, or paste a JSON form for more control:

| App | Example message |
|---|---|
| `holiday_legends` | `{"display_name": "Aurora Dash", "department": "Finance", "q_move": "one huge snowball", "q_spirit": "black cat"}` |
| `ugly_sweater` | `{"theme": "new year's eve", "absurdity": 5, "wearer": "corgi"}`, then reply `a`, `b`, `c` or `cancel` |
| `sneaker_lab` | `{"product_id": "palermo", "theme": "hanukkah", "palette": "midnight"}` |
| `multiverse` | `{"product_id": "mb06", "universe": "cyberpunk"}` |
| `snow_globe` | `{"scene": "office", "who": "our team in ugly sweaters", "dedication": "For IT"}` |
| `action_figure` | `{"figure_name": "Biscuit Blitz", "flair": "light-up antlers, gold high-tops", "pose": "victory leap", "finish": "chrome edition", "slogan": "Have you tried a belly rub?"}` plus a pet photo |
| `holiday_comic` | `{"department": "Finance", "premise": "secret santa chaos", "style": "manga"}` |
| `card_pack` | `{}` (spends a ticket) |
| `snowball_showdown` | `{"opponent": "krampus"}` or `{"mode": "gauntlet"}`, then reply `throw`, `ability` or `switch 2` each turn |
| `nice_list` | `a grumpy yeti, my dog Biscuit, Maya age 8` (the cast) or `{"setting": "ice rink", "cast": "..."}`, plus an optional photo of a cast member |
| `photo_booth` | attach a photo and type `give everyone a santa hat`; then send `now make it snow` to edit the result again |
| `north_pole` | any of the above plus `"challenge_id"` (text only: open a workflow's own app to attach photos) |

Attach photos with the paperclip. They fill the workflow's photo slots in order (for
`holiday_legends`: star, sidekick, place). To pick slots, name them in the JSON:
`{"archetype": "spreadsheet elf", "photos": ["star", "place"]}` with two images attached.

Runs started in the web app are ADK sessions too, but a plain `adk web agents` keeps its own
sessions. To see web runs, press **open it in the ADK dev UI** on any run (the web app starts the
dev UI with its stores), run `uv run festive-web --with-adk-web`, or copy the command on **Runs &
traces**. Ports: `--port` / `--adk-port` on `festive-web`, or `FESTIVE_ADK_WEB_PORT` in `.env`.

![A web-app run opened in the ADK dev UI](docs/gallery/ui/adk-dev-ui.jpg)

## What it costs

About 3 cents per image at public prices; most workflows make one image and the Design Studio
makes three or four. Each run of the app is capped at `FESTIVE_BUDGET_USD` (default $1) and
`FESTIVE_MAX_IMAGES` (default 40); past either cap the workflows stop politely. The Ugly Sweater
spends nothing until you pick, the Showdown makes no images, and demo replays are free.
`FESTIVE_FAKE_IMAGES=1` swaps in free placeholder images.

## When something goes wrong

Failures end the run with a plain message instead of a stack trace: a safety block, a model your
credentials can't use (with the setting to change), or a timeout (never auto-retried, since a
timed-out image may still be billed). If Make Your Own Card can't get a portrait it draws a fallback
avatar. Start with `uv run festive-doctor`, and the Help & FAQ tab in the web app.

## Tests, demos and screenshots

```bash
uv run pytest                                   # offline, free (includes the web app)
uv run pytest -m live tests/live                # every workflow live, nothing faked (about $1.10, 11-15 min)
uv run python scripts/record_demos.py           # re-record every demo replay, about $0.45
uv run python scripts/photo_samples.py          # photo edits and compositions, about $0.20
uv run python scripts/live_demo.py              # the original five live, about $0.25
uv sync --group screenshots                     # Playwright, only for screenshots
uv run python scripts/screenshots.py            # replays the demos, writes docs/gallery/ui (free)
uv run python scripts/rebuild_demo_gifs.py      # redraws demo GIFs after changing motion.py (free)
```

The offline suite stubs the models. The **live suite** (`tests/live`, opt-in with `-m live`)
stubs nothing: it runs every workflow against real Gemini on both surfaces. In the web app,
Playwright clicks the real buttons (form fields, photo tiles, the Ugly Sweater pick, Photo Booth
"Edit this again", the card game's pack, showdown and trade), then checks that every result image
loads, every download serves a real image, the trace and graph fill in and the spend line names a
real model. Demo replays, all 24 advent doors, Runs & traces, the Gallery and the presenter tour
are checked too, and a web run is opened in the real ADK dev UI. In `adk web`, it starts the dev
server and sends each app what its UI sends (text, attached photos, typed answers to a pause,
multi-turn Photo Booth edits, the `north_pole` router). Where a photo goes in,
`gemini-3.1-flash-lite` looks at the result and confirms the corgi or the office really made it
into the picture. Every image lands in `out/live/<timestamp>/` with a `report.json`.
`-k photo_booth` runs one workflow on both surfaces; `FESTIVE_LIVE_DRY=1` checks the suite itself
on placeholder images for a few cents.

## Layout

How it all fits together, how to change a workflow and how to add one:
[docs/developer-guide.md](docs/developer-guide.md).

- `holiday_workshop/` the Python package; all real code lives here (it was called `forever_festive`
  after the original planning notes, see [the name](docs/developer-guide.md#where-the-name-forever-festive-came-from))
- `holiday_workshop/workflows/` one graph per workflow, the root router and the web registry (advent presets)
- `holiday_workshop/web/` the local web app (FastAPI + Server-Sent Events, no build step); `static/demos/` holds the recorded demo runs, `static/help.js` the field tips (add a key when you add a field)
- `holiday_workshop/cards/` the card game: the set list (`sets.py`), rules (`game.py`), binder economy, bosses, card visuals and the committed base art (`assets/`)
- `holiday_workshop/catalog/` the 18 PUMA products (`products.json`) and their packshots (`images/`)
- `holiday_workshop/photos.py` photo slots (star, place, product...), upload parsing and labelled references
- `holiday_workshop/nodes/paid_image.py` the only code that spends image credits; `ledger.py` the transactional spending ledger (SQLite)
- `holiday_workshop/images.py` image provider boundary (Gemini, fake); labels each input image by position
- `holiday_workshop/review.py` Frost, the multimodal reviewer, and the catalog loader
- `holiday_workshop/decisions.py` the Gemini Decisions API client (REST), its Vertex emulation and the test fake; `nice_meter.py` the Nice-o-Meter GIF and readout
- `holiday_workshop/render.py` deterministic card, poster and page rendering; `motion.py` the free GIFs
- `holiday_workshop/art_direction.py` the house look every prompt follows; `fonts/` and `brand/` the bundled type and PUMA wordmark
- `holiday_workshop/styles.py` the shared variety decks
- `agents/` one ADK app per workflow for `adk web`, plus `north_pole` for all of them behind one router
- `playground/` `elf_postcard`, a small commented workflow to copy and experiment with (`uv run adk web playground`)
- `tests/` the offline suite; `tests/live/` the opt-in live suite
- `scripts/` demo recording, screenshots, GIF rebuilds, photo samples and the catalog fetcher
- `docs/` [getting started](docs/getting-started.md), [developer guide](docs/developer-guide.md), [gallery](docs/gallery/README.md), [art direction](docs/art-direction.md), [card game](docs/card-game.md), [models and cost](docs/models-and-cost.md), [what ADK 2.15.1 actually does](docs/spike-report.md)

## For developers

- [Getting started](docs/getting-started.md): prerequisites, API key or ADC, the doctor, a first run, troubleshooting.
- [Developer guide](docs/developer-guide.md): architecture, the anatomy of a workflow, the ADK
  features each workflow shows, how to change or add a workflow, experimenting, tests, ADK gotchas.
- `playground/elf_postcard/workflow.py`: the shape of every workflow in about 100 commented lines.
- `uv run pytest` before every push; `tests/test_root.py` tells you if a new workflow is not wired up everywhere.

## Assumptions to confirm (Kelby's calls)

- **Product references**: the 18 packshots are puma.com images for internal use by PUMA
  colleagues. Point `FESTIVE_CATALOG_DIR` at another folder of approved images to swap them, or
  attach a photo per run. Third-party collaborations (Ferrari, BMW, licensed characters) are left
  out on purpose.
- **Fonts and logos**: open-licence stand-ins are bundled (Anton, Barlow; SIL OFL). PUMA's
  licensed fonts can be dropped into `FESTIVE_FONT_DIR`. The PUMA wordmark is drawn on cards and in
  the web app because this kit is internal only (see `holiday_workshop/brand/README.md`); image
  prompts still ask for unbranded products so the model never invents garbled marks.
- **Local only**: people run this on their own machine with their own key or project. There is
  no hosting, SSO, shared gallery or shared ledger.
- **Photos of people**: Make Your Own Card, Action Figure, Ugly Sweater, Comic and Photo Booth accept
  selfies or colleagues' photos (with their OK). They never leave the person's machine except as
  the model request. Remove the slots in `PHOTO_SLOTS` if your privacy team prefers.
- Everything generated is labelled a fictional AI holiday creation; nothing claims to be for sale.
