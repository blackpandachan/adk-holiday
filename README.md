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

## Run it

```bash
uv sync
uv run pytest                      # offline: fake LLM + fake image provider, costs nothing
uv run adk web agents              # dev UI; pick a challenge from the app list
```

In `adk web`, start a challenge with plain text or a JSON form, e.g. for `ugly_sweater`:
`{"theme": "New Year", "absurdity": 5, "department_joke": "spreadsheets"}`. The
`forever_festive` app takes the same JSON plus `"challenge_id"`. Ugly Sweater pauses and asks
you to pick a, b or c.

By default `adk web` uses fake images (free solid-colour squares) so you can click through every
flow. For real images set `GEMINI_API_KEY`, `FESTIVE_LIVE_IMAGES=1` and an event cap such as
`FESTIVE_EVENT_BUDGET_USD=2`. The text agents always call Gemini, so `adk web` needs
`GEMINI_API_KEY` set even with fake images (flash-lite text costs fractions of a cent per run).

Live end-to-end demo of all four (about $0.15-0.30, cards saved to `out/`):

```bash
FESTIVE_EVENT_BUDGET_USD=1 uv run python scripts/live_demo.py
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
- **Event budget cap**: `FESTIVE_EVENT_BUDGET_USD` defaults to 0, which blocks paid images.
- **Hosting, SSO, gallery**: not built. `adk web` is the UI for now (Kelby: acceptable).
- **Portrait upload** for Legends: off until privacy approval; the portrait is a fictional avatar.
- **Ledger**: in-memory SQLite per process for local use; set `FESTIVE_LEDGER_PATH` to persist.
