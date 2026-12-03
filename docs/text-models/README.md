# Text model check: Flash-Lite vs Gemini 4 Hydrogen (2026-12-02)

**Recommendation: keep `gemini-3.1-flash-lite` as the default. Hydrogen is not worth it here.**
No run so far has shown a text-quality problem (the one content issue was a logo inside an image,
which is an image-model problem; the Tribunal's Decisions API check now catches that). If we want
a text upgrade, `gemini-3.5-flash-lite`, the documented successor to 3.1 Flash-Lite, is the cheap
one to try: same speed, about 1.5x the (tiny) cost, slightly livelier writing.

Method: `scripts/compare_text_models.py` runs 8 of our real text agents (their real instructions
and output schemas, built by the workflows) on the exact inputs from the recorded demo runs, one
call per model. Full outputs side by side:

- [3.1 Flash-Lite vs Gemini 4 Hydrogen (default thinking, high)](gemini-3.1-flash-lite-vs-gemini-4-hydrogen.md)
- [3.1 Flash-Lite vs Gemini 4 Hydrogen, thinking level low](gemini-3.1-flash-lite-vs-gemini-4-hydrogen@low.md)
- [3.1 Flash-Lite vs 3.5 Flash-Lite](gemini-3.1-flash-lite-vs-gemini-3.5-flash-lite.md)

| Model | Seconds per step | Cost for the 8 steps | Cost per text step |
|---|---|---|---|
| `gemini-3.1-flash-lite` (today) | 1.1 to 2.1 | $0.0022 | about $0.0003 |
| `gemini-3.5-flash-lite` | 1.0 to 1.8 | $0.0033 | about $0.0004 |
| `gemini-4-hydrogen`, thinking low | 2.0 to 5.8 | $0.0432 | about $0.005 |
| `gemini-4-hydrogen`, default (high) | 3.4 to 11.9 | $0.0797 | about $0.010 |

Prices per 1M tokens (Standard tier): Flash-Lite 3.1 $0.25 in / $1.50 out, 3.5 $0.30 / $2.50,
Hydrogen $1.50 / $7.50. Hydrogen's thinking tokens bill as output and were 200 to 2,000 per call.

What Hydrogen did better: more specific callbacks to the input (the letter mentions blaming the
printer; the snow globe rhyme names the Palermos and the dedication), true four-line verse where
Flash-Lite sometimes runs lines together (we already split those in `plaque_lines`), and no
clipped strings (Flash-Lite's card ability ran past the schema limit and was clipped with "…").

What it did worse: 3 to 8 times slower per step (a run has one to three text steps in sequence,
so 5 to 20 extra seconds of waiting), 18 to 36 times the text cost (still small next to a 3-cent
image, but it would add 15 to 50 percent to a one-image run), it wrote our "fictional concept"
guard rails into the launch copy ("This fictional concept is strictly for daydreaming"), and it
doubled the "P.S." prefix in Santa's letter.

None of these differences fix a problem anyone has reported, so the speed and cost are not
justified. Switch per role later if a specific step needs it: `FESTIVE_TEXT_MODEL` sets every
text agent, and `default_model_for(role)` in `holiday_workshop/workflows/common.py` is where a
per-role choice would go.

Spend for these comparisons: about $0.13 (three runs of 16 calls).
