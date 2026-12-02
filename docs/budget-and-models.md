# Image credits, models and test budget (challenges 01-04)

Approved by Kelby on 2026-12-02. This supersedes planning-kit decision **D05** (10 image credits) and the
"Snowflake wallet" and "Cost model" sections of `docs/04-governance-and-cost.md` for the four in-scope
challenges. The calculator is `forever_festive/budget.py`, and the defaults are in `forever_festive/settings.py`.

## Models

Prices are from Google's official pricing and models pages (Gemini Developer API, Standard tier), checked
2026-12-02. These are not PUMA contract rates.

| Model | ID | Status | Output image price | Notes |
|---|---|---|---|---|
| Nano Banana 2 Lite | `gemini-3.1-flash-lite-image` | Stable | $0.0336 per 1K image (1K only) | Not optimized for multiple references or multi-turn editing. Input $0.25 per 1M tokens. |
| Nano Banana 2.1 | `gemini-nano-banana-2.1` | New | 1K $0.0336, 2K $0.0504, 4K $0.113 | Up to 14 reference images and editing. Batch is half price. Input $1.50 per 1M tokens. |
| Nano Banana 2 | `gemini-3.1-flash-image` | Stable | 512px $0.045, 1K $0.067, 2K $0.101, 4K $0.151 | Fallback only. No batch pricing listed. |
| Flash-Lite (text) | `gemini-3.1-flash-lite` | Stable | $0.25 input, $1.50 output per 1M tokens | All agents, review and routing. |

No image model has a free tier. Output resolution stays at 1K.

| Challenge | Image model | Planned images per run | Per-run cap |
|---|---|---|---|
| 01 Sneaker Lab | 2.1 (silhouette reference + one revision) | 2 | 3 |
| 02 Legends | Lite (fictional avatar; portrait upload still needs privacy approval) | 1 | 2 |
| 03 Multiverse | 2.1 (edits a product reference image) | 1 | 2 |
| 04 Ugly Sweater | Lite (one image after the person picks a concept) | 1 | 2 |

Code mapping: `Settings.image_model_for(challenge_id)` reads `DEFAULT_IMAGE_MODEL_BY_CHALLENGE` in
`forever_festive/settings.py`. Override one challenge with `FESTIVE_IMAGE_MODEL_<CHALLENGE_ID>` (for example
`FESTIVE_IMAGE_MODEL_SNEAKER_LAB`), or set `FESTIVE_TEST_ALL_LITE=1` to run everything on Lite while testing.

## Wallet

- **8 image credits per employee** (`FESTIVE_IMAGE_CREDITS`): 5 planned images plus 3 retries that can be
  used on any challenge.
- **Per-challenge cap:** planned images plus 1 retry. This replaces the flat "max two attempts per challenge",
  which would have blocked a retry on Sneaker Lab.
- `failed_no_charge` returns the credit, so retries only cover images that were billed but unusable.
  `uncertain` keeps its reservation until reconciliation.
- Text attempts stay at 25, with one active run at a time.

## Cost per participant (output images only, every credit used)

| Plan | Per participant | +20% contingency | 1,000 eligible at 60% participation, +20% |
|---|---|---|---|
| 8 credits, model plan above | $0.27 | $0.32 | $194 |
| 8 credits, all on Nano Banana 2 | $0.54 | $0.64 | $386 |
| Old: 10 credits, 75/25 mix | $0.42 | $0.51 | $304 |

Retries are priced at the dearest planned model. Because 2.1 and Lite cost the same, that makes no difference
today.

## Testing on the $25 dev key

| Item | Estimate |
|---|---|
| Mocked CI | $0 |
| 100 text-only prompt-tuning runs | about $2 |
| Benchmark: 5 prompts x 4 challenges x 2 models (2.1/Lite vs Nano Banana 2) | about $2 |
| 50 live runs per challenge (200 total, about $0.06 each, Sneaker Lab about $0.09) | about $12 |
| **Total** | **about $16, leaving about $9 spare** |

Running benchmark sets through the Batch API roughly halves their image cost.

## Guesses (verify before launch)

- Text tokens per run (about 20,000 to 30,000 in and 5,000 to 8,000 out) are estimates, not measurements.
- Reference-image input cost is assumed to be under a cent per run.
- Safety-blocked requests are assumed not to be billed for an output image. This hasn't been checked.
- 3 retries is a judgment call. Re-roll rates haven't been measured.
- Nano Banana 2.1 is labelled New, and its quality on these prompts hasn't been benchmarked yet.
- The 60% participation rate and 20% contingency come from the planning kit.
