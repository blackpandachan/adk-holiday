# Models and cost

Defaults (all overridable in `.env`, see `.env.example`):

| Use | Model | Public price (1K image) |
|---|---|---|
| Text agents, reviewer | `gemini-3.1-flash-lite` | fractions of a cent per call |
| Santa's Gift Check judgments (Decisions API) | `gemini-decision-1` | $0.10 per 1M input tokens, 0 output: about $0.0003 per check (15 questions) |
| Santa's Gift Check storyteller (`FESTIVE_STORY_MODEL`) | the text model; `gemini-4-neon` optional | Flash-Lite 0.04 cents, Neon about 5 cents per story |
| Every image workflow (Nano Banana 2.1) | `gemini-nano-banana-2.1` | about $0.034 |
| Cheap testing (`FESTIVE_TEST_ALL_LITE=1`) | `gemini-3.1-flash-lite-image` | about $0.034 |
| Not used by default | `gemini-3.1-flash-image` (Nano Banana 2) | about $0.067 |

Prices are the public Gemini Developer API list prices checked on 2026-12-02; Vertex and contract
pricing can differ. A typical creation costs 3 to 7 cents; the Design Studio makes 3 or 4 images (10 to 14 cents).

Spend guards, per run of the app:

- `FESTIVE_BUDGET_USD` (default `1`): image spend cap at list price. Past it, workflows stop politely.
- `FESTIVE_MAX_IMAGES` (default `40`): image count cap.
- `FESTIVE_TEST_ALL_LITE=1`: every workflow on the Lite image model.
- `FESTIVE_FAKE_IMAGES=1`: free placeholder images (text agents still call Gemini).

Image calls are never retried automatically: a timed-out image may still be billed.

Should text move to Gemini 4 Hydrogen? We checked on 2026-12-02 with 8 real agents side by side:
no. It is 3 to 8 times slower and 18 to 36 times the text cost for modest gains, and nothing has
been reported wrong with Flash-Lite's text. Details and full outputs: [text-models](text-models/README.md).
