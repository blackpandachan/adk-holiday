# Forever Festive

Internal holiday AI workshop on Google ADK 2.x graph workflows. Four challenges are in scope
(Kelby, 2026-12-02):

| Challenge | Workflow | ADK pattern shown | Images | Image model |
|---|---|---|---|---|
| Santa's Sneaker Lab | `forever_festive/workflows/sneaker_lab.py` | reference conditioning, typed review, bounded maker-checker cycle | 1-2 | Nano Banana 2.1 |
| PUMA Legends: Holiday Edition | `holiday_legends.py` | parallel fan-out (portrait, stats, lore) + `JoinNode`, card assembly | 1 | Nano Banana 2 Lite |
| The PUMA Multiverse | `multiverse.py` | deterministic routing by universe, product image edit, fidelity review | 1 | Nano Banana 2.1 |
| Ugly Sweater Championship | `ugly_sweater.py` | three parallel designers, judge, `RequestInput` pick | 1 | Nano Banana 2 Lite |

Text agents use `gemini-3.1-flash-lite`. All models are env-configurable (`.env.example`,
`docs/budget-and-models.md`).

## Quick start (about 2 minutes)

```bash
git clone https://github.com/blackpandachan/adk-holiday && cd adk-holiday
uv sync
cp .env.example .env          # then add GEMINI_API_KEY, or use Vertex ADC (see the file)
uv run festive-doctor         # checks credentials, model access and the output folder (free)
uv run adk web agents         # open http://localhost:8000 and pick a challenge
```

Every image and finished card is saved to `out/<challenge>/<session>/` and is also downloadable
from the Artifacts tab in `adk web`.

### Playing in adk web

Type a description in plain words, or paste a JSON form for more control:

| App | Example message |
|---|---|
| `holiday_legends` | `{"display_name": "Aurora Dash", "archetype": "Ice Sprinter", "traits": ["fearless"]}` |
| `ugly_sweater` | `{"theme": "New Year", "absurdity": 5, "department_joke": "spreadsheets"}`, then reply `a`, `b`, `c` or `cancel` |
| `sneaker_lab` | `{"product_id": "palermo", "theme": "midnight snowfall", "palette": ["blue", "silver"]}` |
| `multiverse` | `{"product_id": "rs-x", "universe": "cyberpunk"}` (also `gingerbread`, `fantasy`, `space`, `arctic_expedition`) |
| `forever_festive` | any of the above plus `"challenge_id"` |

**Bring your own product:** in `sneaker_lab` or `multiverse`, attach a photo of a shoe or product
(paperclip icon) and leave out `product_id`. Your photo becomes the reference image. Use product
photos only, not photos of people.

### What it costs

Roughly 3 to 7 US cents per creation at public prices, mostly the image. Each run of the app is
capped at `FESTIVE_BUDGET_USD` (default $1) and `FESTIVE_IMAGE_CREDITS` images (default 8); past
either cap the workflows stop politely. `FESTIVE_FAKE_IMAGES=1` swaps in free placeholder images.

### When something goes wrong

Failures end the run with a plain message instead of a stack trace: a safety block, a model your
credentials can't use (with the setting to change), or a timeout (never auto-retried, since a
timed-out image may still be billed). If Legends can't get a portrait it draws a fallback avatar.
`uv run festive-doctor --ping` makes one tiny text call to prove everything end to end.

### Tests and the live demo

```bash
uv run pytest                          # offline, free
uv run python scripts/live_demo.py     # all four live, about $0.15-0.30
```

## Layout

- `forever_festive/workflows/` challenge graphs and the root router
- `forever_festive/nodes/paid_image.py` the only code that spends image credits
- `forever_festive/ledger.py` transactional credit ledger (SQLite now, Postgres later)
- `forever_festive/images.py` image provider boundary (Gemini, fake)
- `forever_festive/review.py` Frost multimodal reviewer + approved product catalog
- `forever_festive/render.py` deterministic card rendering (all text drawn here)
- `forever_festive/schemas/contracts.py` typed contracts
- `agents/` `adk web` entry points
- `docs/spike-report.md` what ADK 2.15.1 actually does; `docs/budget-and-models.md` credits and cost

## Assumptions to confirm (Kelby's calls)

- **Product references**: `forever_festive/catalog/products.json` is a placeholder list of public
  PUMA silhouettes with no images. Approved reference images and the right to use them are PUMA's
  decision. Drop approved files into `FESTIVE_CATALOG_DIR`; until then Sneaker Lab and Multiverse
  generate from the text description and the reviewer can't verify the silhouette.
- **Fonts and logos**: none bundled. Cards use Pillow's default font until approved fonts are
  placed in `FESTIVE_FONT_DIR`. No logos are drawn.
- **Local kit**: people run this on their own machine with their own key or project. There is no
  hosting, SSO, shared gallery or shared ledger; the credit ledger is in memory per run.
- **Portrait upload** for Legends: off until privacy approval; the portrait is a fictional avatar.
