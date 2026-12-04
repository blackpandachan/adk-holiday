# Developer guide

How the code fits together, how a workflow is built, and how to change one, add one or just
experiment with Google ADK. New here? Run it first with [getting-started.md](getting-started.md).

**Contents:** [The name](#where-the-name-forever-festive-came-from) ·
[Repo map](#repo-map) · [Architecture](#architecture) · [Anatomy of a workflow](#anatomy-of-a-workflow) ·
[Shared building blocks](#shared-building-blocks) · [Change a workflow](#change-an-existing-workflow) ·
[Add a workflow](#add-a-new-workflow) · [Experiment](#experiment-with-adk) · [Tests](#tests) ·
[ADK gotchas](#adk-gotchas-we-hit) · [Glossary](#glossary)

## Where the name "Forever Festive" came from

The project started from a planning kit called *Forever Festive* (an internal concept for a
holiday AI workshop with eight "challenges"). The code grew from that plan, so the Python package
was first called `forever_festive`. It is now `holiday_workshop`, and the product is the
**PUMA North Pole Workshop**. A few traces of the original plan remain on purpose, because
renaming them would break saved runs, `.env` files or the JSON API:

- **`FESTIVE_*` environment variables** and the **`festive-doctor` / `festive-web`** commands.
- **"challenge"** means "workflow" in the code: `challenge_id`, `CHALLENGE`, `ChallengeId`,
  `FESTIVE_IMAGE_MODEL_<CHALLENGE>`. The `north_pole` router takes `{"challenge_id": ...}`.

The planning kit itself is not in this repo and you do not need it.

## Repo map

```text
adk-holiday/
├── agents/                 # ADK apps for `adk web agents`: one folder per workflow + north_pole router
│   └── snow_globe/
│       ├── __init__.py     #   from . import agent
│       └── agent.py        #   app = App(name="snow_globe", root_agent=snow_globe.build(), ...)
├── playground/             # `adk web playground`: elf_postcard, a small commented workflow to copy
├── holiday_workshop/       # the Python package: all real code lives here
│   ├── workflows/          #   one module per workflow (the graphs), root.py router, registry.py (web forms, advent)
│   ├── nodes/              #   reusable graph steps: paid_image.py (the only code that pays for images)
│   ├── schemas/            #   pydantic contracts shared by workflows (CreativeBrief, CreationResult...)
│   ├── web/                #   the workshop web app: FastAPI server + static HTML/JS/CSS, recorded demos
│   ├── cards/              #   the card game (rules, binder, art)
│   ├── catalog/            #   18 PUMA products and packshots
│   ├── services.py         #   dependency injection: image provider, reviewer, decider, ledger
│   ├── settings.py         #   every FESTIVE_* setting and the model per workflow
│   ├── auth.py             #   API key vs Vertex ADC detection
│   ├── ledger.py           #   SQLite spend ledger (budget and image caps)
│   ├── images.py           #   image provider boundary (Gemini or fake)
│   ├── outputs.py          #   save as ADK artifact + file under out/
│   ├── photos.py           #   photo slots for uploaded images
│   ├── render.py, motion.py#   deterministic cards, posters, pages and GIFs (Pillow, no model)
│   ├── styles.py, art_direction.py  # variety decks and the house look every prompt shares
│   └── prompts/global.md   #   the instruction prefix every agent gets
├── tests/                  # offline suite (fakes, free); tests/live/ opt-in live suite; tests/spike/ ADK behaviour checks
├── scripts/                # demo recording, screenshots, GIF rebuilds, catalog fetcher, model comparisons
└── docs/                   # this guide, getting started, gallery, art direction, card game, models and cost
```

Rule: **all logic lives in `holiday_workshop/`.** The folders in `agents/` and `playground/`
are thin ADK entry points that only build an `App`. That keeps one copy of each workflow,
shared by `adk web`, the web app and the tests.

Rule: **no folder in `agents/` or `playground/` may share a name with an importable package.**
`adk web` puts that folder first on `sys.path`, so `agents/holiday_workshop/` would hide the real
package and break every app. `tests/test_root.py` loads every app the way `adk web` does to catch
this.

## Architecture

Two front doors, one engine:

```text
 adk web agents  ──►  agents/<id>/agent.py ──┐
 (ADK dev UI)                                 │   App(root_agent=Workflow)
                                              ├─► holiday_workshop/workflows/<id>.py  build() -> Workflow graph
 festive-web     ──►  web/server.py ──────────┘        │
 (workshop app)       Runner + SSE timeline            ├─ agents (Gemini text, structured output)
                                                       ├─ function nodes (plain Python)
                                                       └─ nodes/paid_image.generate_artwork
                                                                │
                              services.get_services() ◄─────────┘
                              ├─ ledger   (reserve → dispatch → complete; caps spend)
                              ├─ images   (GeminiImageProvider or FakeImageProvider)
                              ├─ reviewer (multimodal checks), decider (Decisions API)
                              └─ settings (models, caps from .env)
                                                                │
                              outputs.save_output ──► ADK artifact + out/<id>/<session>/<file>
```

What happens on one run:

1. **Entry.** `adk web` loads `agents/<id>/agent.py`; the web app looks the workflow up in
   `workflows/registry.py`. Both end up with the graph from `workflows/<id>.build()` inside an
   ADK `App` with resumability on, and run it with an ADK `Runner` and a session.
2. **Intake.** The first node parses the person's message (JSON or plain text) into a pydantic
   form with `parse_form`, pulls attached photos into slots, rolls any "surprise me" choices with
   a seed from the session id, stores what later nodes need in `ctx.state`, and yields a
   **route**: `ok`, or `invalid` (which ends the run before anything is spent).
3. **Agents.** LLM agents built with `make_agent` get the intake output as their user message and
   return JSON matching an `output_schema`. Parallel agents fan out from one edge and meet in a
   `JoinNode`, which hands the next node a dict keyed by agent name.
4. **Paid image.** A function node calls `generate_artwork(...)`, which reserves budget in the
   ledger, calls the image model once (never retried), and saves the image as an ADK artifact
   and a file.
5. **Render.** Plain Pillow code draws the card, poster or GIF (`render.py`, `motion.py`): text
   and logos are never left to the image model.
6. **Result.** The last node yields a message for the chat and a `CreationResult` as its output.
   The web app streams every event to the page (timeline, graph, Behind the AI); `adk web` shows
   the same events in its dev UI.

The web app keeps its sessions in `out/adk_sessions.db` and its artifacts in
`out/.adk_artifacts`. `holiday_workshop/web/adk_dev_ui.py` builds the `adk web` command that opens
those stores (`--port`, a `sqlite+aiosqlite:///` session URL and a `file:///` artifact URI, both
from `Path.as_uri()`/`as_posix()` so Windows drive paths survive), probes the dev UI
(`GET /api/adk-web`) and starts it on request (`POST /api/adk-web/start`, or
`festive-web --with-adk-web`). Every "open it in the ADK dev UI" link goes through that, so any web
run opens in the dev UI. `tests/test_adk_dev_ui.py` covers Windows paths and the real hand-off.

## Anatomy of a workflow

Every module in `holiday_workshop/workflows/` has the same shape. `snow_globe.py` is the
shortest real one; `playground/elf_postcard/workflow.py` is the same shape with comments on
every line that matters. Read them side by side.

```python
CHALLENGE = "snow_globe"                # the workflow id: folder names, output folder, settings key
PHOTO_SLOTS = [PRODUCT, FIGURINES, PLACE]  # optional uploaded images, in order (photos.py)

class GlobeForm(BaseModel):             # the input form: JSON keys, all with defaults
    model_config = ConfigDict(extra="forbid")
    scene: str = Field(default=SURPRISE, max_length=120)
    ...

def build(model_for=default_model_for, name=CHALLENGE) -> Workflow:
    async def intake(ctx, node_input):   # function node: validate, roll surprises, route
        ...
        yield Event(message="Building a ...", state={...})
        yield Event(route="ok", output=json.dumps({...}))

    designer = make_agent(f"{name}_scene_designer", role="art_director",
                          output_schema=CreativeBrief, instruction="You are Stitch ...")
    poet = make_agent(f"{name}_plaque_poet", role="copywriter", output_schema=Plaque, ...)
    join = JoinNode(name=f"{name}_join")

    @node(name=f"{name}_make")
    async def make(ctx, node_input):     # node_input = {"<name>_scene_designer": {...}, "<name>_plaque_poet": {...}}
        brief = as_model(node_input[f"{name}_scene_designer"], CreativeBrief)
        art = await generate_artwork(ctx, brief, slot="globe", challenge_id=CHALLENGE, references=refs)
        card = await save_output(ctx, CHALLENGE, "card.png", render_card(...), "image/png")
        yield Event(message="Your snow globe is ready.")
        yield Event(output=CreationResult(...).model_dump())

    return Workflow(name=name, edges=[
        ("START", intake),
        (intake, {"ok": (designer, poet)}),   # route "ok" fans out to both agents in parallel
        ((designer, poet), join, make),       # both feed the join, then make runs once
    ])
```

Why it is built this way:

- **`build()` is a factory with `model_for`.** Tests pass a fake LLM per role; production uses the
  configured text model. `name` is a parameter so the `north_pole` router can embed every graph.
- **Node names are prefixed with the workflow name.** ADK requires unique node names in a graph,
  and the router nests all eleven graphs in one.
- **Deterministic code decides; models create.** Routing, dice rolls, scores, rarity, layout and
  lettering are Python. Models write briefs and copy, draw pictures and judge images.
- **Nothing is spent before validation.** `invalid` routes end the run with a friendly message.
- **One paid path.** Only `generate_artwork` calls an image model, so the budget caps always hold.

ADK features used, with the workflow that shows each one best:

| ADK feature | Where to look | ADK docs |
|---|---|---|
| Graph `Workflow(edges=[...])`, function nodes, `Event(output, route, state, message)` | every workflow; `playground/elf_postcard` | [Graph workflows](https://adk.dev/graphs/) |
| Routes (dict edges), including a route to one of many | `multiverse.py` (12 universe directors), `root.py` | [Graph routes](https://adk.dev/graphs/routes/) |
| Parallel fan-out + `JoinNode` | `snow_globe.py`, `holiday_comic.py`, `card_pack.py` | [Data handling](https://adk.dev/graphs/data-handling/) |
| Bounded loop (a routed back-edge) | `sneaker_lab.py` (review → revise once), `snowball_showdown.py` (turns) | [Graph routes](https://adk.dev/graphs/routes/) |
| Human in the loop: `RequestInput` + `ctx.resume_inputs` | `ugly_sweater.py` (pick a, b or c), `snowball_showdown.py` | [Human input](https://adk.dev/graphs/human-input/) |
| Structured output agents (`output_schema`) | `workflows/common.py` `make_agent` | [Gemini models](https://adk.dev/agents/models/google-gemini/) |
| Session state (`ctx.state`) and artifacts (`ctx.save_artifact`) | `outputs.py`, `photos.py` | [State](https://adk.dev/sessions/state/), [Artifacts](https://adk.dev/artifacts/) |
| `App` with resumability (pauses survive restarts) | `agents/*/agent.py`, `web/server.py` | [Apps](https://adk.dev/apps/), [Resume](https://adk.dev/runtime/resume/) |
| Nested workflows behind a router | `workflows/root.py` (`north_pole`) | [Workflows](https://adk.dev/workflows/) |
| Dev UI | `uv run adk web agents` | [Web interface](https://adk.dev/runtime/web-interface/) |

## Shared building blocks

| Module | Use it for |
|---|---|
| `workflows/common.py` | `make_agent` (structured single-turn agent with the global prompt), `parse_form` (JSON or plain text into a form), `as_model` (agent output dict back into a model), `default_model_for` |
| `nodes/paid_image.py` | `generate_artwork(ctx, brief, slot=..., challenge_id=..., references=...)`; raises `FriendlyStop` subclasses with messages safe to show. Pass `marks=TEXT_ONLY_MARKS` when the image must contain quoted words (comics, toy boxes) |
| `outputs.py` | `save_output` (artifact + file), `save_motion` (best-effort GIF), `describe_saved` |
| `photos.py` | photo slots (`STAR`, `PLACE`, `PRODUCT`...), `extract_photos`, `save_photos`, `load_references` (labelled reference images for the model) |
| `review.py` | the product `catalog()`, `reference_part(product)`, and Frost the multimodal reviewer |
| `decisions.py` | the Gemini Decisions API client (calibrated yes/no, choice and score questions) |
| `render.py`, `motion.py` | `render_card`, `render_poster`, `render_page`; `shake_gif`, `spin_gif`, `holo_gif`... |
| `styles.py`, `art_direction.py` | variety decks (`ART_STYLES`, `SEASONS`, `PALETTES`, `pick`, `rng_for`) and `director_rules(...)` for the house look |
| `schemas/contracts.py` | `CreativeBrief` (what every image step consumes), `CreationResult` (what every workflow ends with), `LlmOutput` (base for agent outputs: ignores extra keys, clips long strings) |
| `services.py` | `get_services()` / `set_services()`: swap real providers for fakes without touching graphs |

## Change an existing workflow

| You want to... | Edit |
|---|---|
| change what an elf writes or how a picture looks | that agent's `instruction=` in `workflows/<id>.py`; the house look in `art_direction.py`; the prefix every agent gets in `prompts/global.md` |
| add a universe, scene, knit, wearer... | the dict in the workflow module (`SCENES`, `UNIVERSES`...). The web form's options are read from the same dict |
| add or change a form field | the workflow's form class, its field in `registry.py` (`WORKFLOWS`), and a tip in `web/static/help.js` (a test fails if a field has no tip) |
| change the graph | the `edges=[...]` at the end of `build()`; node names stay prefixed with `name` |
| use another model | `.env`: `FESTIVE_TEXT_MODEL`, `FESTIVE_IMAGE_MODEL_<ID>` (see `settings.py`); or the default in `settings.DEFAULT_IMAGE_MODEL_BY_CHALLENGE` |
| change the card or poster layout | `render.py` (free to iterate: no model call) |
| add an advent door | `ADVENT` in `registry.py` |
| refresh the recorded demo | `uv run python scripts/record_demos.py` (costs real images; see the README) |

After a change: `uv run pytest` (free), then try it in `uv run adk web agents` with
`FESTIVE_FAKE_IMAGES=1` while you iterate on text, and without it for one real image.

## Add a new workflow

The fastest route is to copy the playground starter and promote it.

1. **Write the graph.** Copy `playground/elf_postcard/workflow.py` to
   `holiday_workshop/workflows/<id>.py`. Set `CHALLENGE = "<id>"`, use relative imports
   (`from ..nodes.paid_image import ...`), end with a `CreationResult` output if the web app
   should show a result card, and keep every node name prefixed with `name`.
2. **Register it.** Add it to each of these (the test in step 5 names any you miss):
   - `workflows/root.py`: `BUILDERS["<id>"] = <id>.build` (the router; the source of truth)
   - `agents/<id>/__init__.py` (`from . import agent`) and `agents/<id>/agent.py` (copy any
     sibling; set `App(name="<id>", ...)`. The app name must equal the folder name)
   - `schemas/contracts.py`: add `"<id>"` to `ChallengeId`
   - `settings.py`: add `"<id>"` to `DEFAULT_IMAGE_MODEL_BY_CHALLENGE`
   - `workflows/registry.py`: an entry in `WORKFLOWS` (title, blurb, cost, patterns, steps,
     fields) so the web app shows it
3. **Web polish (optional).** A tip per field in `web/static/help.js` (required by a test once the
   field is in the registry), an emoji in `EMOJI` in `web/static/app.js`, elf names for new node
   suffixes in `ROLES` in `web/server.py`, a door in `ADVENT`.
4. **Test it offline.** Add `tests/test_<id>.py` modelled on `tests/test_snow_globe.py`: a
   `SchemaLlm` with one canned answer per output schema, a `Harness`, and asserts on what was
   called and spent. Add the id to the expected list in `tests/test_web.py` if that test lists
   workflows.
5. **Run** `uv run pytest`. `tests/test_root.py::test_every_workflow_is_wired_everywhere` lists
   anything not registered, and `test_adk_web_discovers_and_loads_every_app` proves `adk web`
   can load it.
6. **Try it live** in `uv run adk web agents`, then in `uv run festive-web`. Optionally record a
   demo (`scripts/record_demos.py`) and add a live case to `tests/live/`.

## Experiment with ADK

- **Start in the playground.** `uv run adk web --reload_agents playground` runs the Elf
  Postcard and picks up your edits as you save. Change the edges, add a node, add a route, then
  start a new session in the dev UI. Text calls
  cost fractions of a cent; images only run when you send `"image": true`.
- **Make a new playground app** by copying `playground/elf_postcard/` to
  `playground/<your_name>/` and renaming the `App`. Nothing else is needed for `adk web
  playground` to list it. Keep folder names unique and never name one after a package.
- **Watch the events.** In the dev UI, the Events tab shows every node's output, route and state
  change; the Trace and graph views show what ran in which order. In the web app,
  **Behind the AI** shows the same per node.
- **Stay free while iterating.** `FESTIVE_FAKE_IMAGES=1` swaps in placeholder images.
  `FESTIVE_BUDGET_USD=0.10` caps a session at three images.
- **Script it.** `tests/fakes.py` has `Harness`, which runs any graph through a real ADK `Runner`
  with in-memory sessions; it works the same from a script or a notebook:

  ```python
  import asyncio
  from playground.elf_postcard.workflow import build
  from tests.fakes import Harness, messages

  async def main():
      h = Harness(build())                 # real models; set FESTIVE_FAKE_IMAGES=1 for free images
      print("\n".join(messages(await h.start("a postcard for the design team"))))

  asyncio.run(main())
  ```

- **Learn what ADK really does.** `tests/spike/` and [spike-report.md](spike-report.md) pin down
  ADK 2.15.1 behaviour (routes, joins, pauses, resumes, artifacts). Read them before relying on an
  edge case.
- **Upgrading ADK.** The versions are pinned in `pyproject.toml`; bump them only together with a
  run of `uv run pytest` (including `tests/spike`) and one live run.

## Tests

| Command | What it does | Cost |
|---|---|---|
| `uv run pytest` | offline suite: every workflow with fake models and images, the web API, `adk web` loading, docs links | free, about a minute |
| `uv run pytest tests/test_snow_globe.py` | one workflow | free |
| `uv run pytest -m live tests/live` | every workflow live on both surfaces, nothing faked | about $1.10 |
| `uv run pytest -m live tests/live -k photo_booth` | one workflow live | a few cents |
| `FESTIVE_LIVE_DRY=1 uv run pytest -m live tests/live` | the live suite on placeholder images | a few cents |

How the offline tests fake things (`tests/fakes.py`, `tests/conftest.py`):

- `conftest.py` sets `FESTIVE_FAKE_IMAGES=1` and sends outputs to a temp folder for every test.
- `install_services()` installs a fresh in-memory ledger and `FakeImageProvider` (records each
  call in `svc.images.calls`).
- `SchemaLlm(answers={...})` answers each agent by the name of its `output_schema`
  (`"CreativeBrief"`, `"Plaque"`...), and records which schemas were asked in `llm.calls`.
- `Harness(workflow)` runs the graph through a real ADK `Runner`; `start(text)` starts a session,
  `resume(...)` answers a `RequestInput`, `final_output(events)` returns the `CreationResult`.

## ADK gotchas we hit

From [spike-report.md](spike-report.md) and building the workflows on google-adk 2.15.1:

- **An unmatched route ends the run silently.** Validate before routing, and give every route a
  destination or end it on purpose (several `edges=[...]` lists note which routes end the run).
- **A `JoinNode` after mutually exclusive routes never fires.** Join only branches that all run.
- **Agent output reaches the next node as a dict**, not your pydantic model: use `as_model`.
- **Fields omitted from a `RequestInput` reply arrive as `None`**, not the pydantic default.
  `adk web` replies with free text, so parse replies yourself (see `ugly_sweater.py`).
- **Gemini rejects `additionalProperties`**: agent output schemas extend `LlmOutput`
  (extra="ignore"), never `extra="forbid"`.
- **Image models return JPEG**, and sometimes add captions or logos despite "no text": the
  prompts end with a brand guard and the renderer draws all lettering.
- **Image calls are never retried**: a timed-out image may still be billed.

## Glossary

| Term | Meaning |
|---|---|
| workflow / challenge | one graph in `holiday_workshop/workflows/`. "Challenge" is the older word, kept in `challenge_id` |
| app | an ADK `App` wrapping one workflow, one per folder in `agents/` |
| `north_pole` | the router app: every workflow behind one entry, chosen by `challenge_id` |
| the elves | the agent personas shown in the UI: Jingle (creative director), Stitch (art), Tinsel (copy), Frost (reviewer/judge), Bow (layout and rendering) |
| slot | a named place for an uploaded photo (star, sidekick, place, product, figurines...) |
| surprise | a form value that is rolled with a seed from the session id, so a run can be repeated |
| brief | a `CreativeBrief`, the structured image prompt an art-director agent writes |
| ledger | the SQLite record of image spend that enforces `FESTIVE_BUDGET_USD` and `FESTIVE_MAX_IMAGES` |
| demo | a recorded real run in `web/static/demos/<id>/`, replayed for free |
| advent door | a preset over a workflow in `ADVENT` (`registry.py`) |
