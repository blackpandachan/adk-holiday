# Art direction: PUMA North Pole

The first live outputs were competent but generic: soft watercolour, fireplace bokeh, wooden
tables, and a plain card frame in Pillow's default font. Nothing about them said PUMA. This
refresh changes three things: how prompts are written, what the images look like, and how the
cards and poster are laid out.

![Before and after: trading card](gallery/v2/compare-trading-card.jpg)

## 1. What the prompting guides agree on

Sources (read 2026-12-02):
[Google Cloud: Ultimate prompting guide for Nano Banana](https://cloud.google.com/blog/products/ai-machine-learning/ultimate-prompting-guide-for-nano-banana),
[Google DeepMind: Gemini image prompt guide](https://deepmind.google/models/gemini-image/prompt-guide/),
[Google: 7 tips for Nano Banana Pro](https://blog.google/products/gemini/prompting-tips-nano-banana-pro/),
[Google Developers: How to prompt Gemini 2.5 Flash Image](https://developers.googleblog.com/en/how-to-prompt-gemini-2-5-flash-image-generation-for-the-best-results/),
[OpenAI: GPT Image prompting guide](https://developers.openai.com/api/docs/guides/image-prompting) and
[cookbook](https://developers.openai.com/cookbook/examples/multimodal/image-gen-models-prompting-guide),
[fal.ai: Nano Banana Pro prompting guide](https://fal.ai/learn/tools/nano-banana-pro-prompting-guide).

| Rule | What we do now |
|---|---|
| Write sentences, not keyword lists, and say what the image is for. | Every prompt opens with its purpose, e.g. "A hero image for a bold sports-brand holiday campaign:". |
| Order: subject, action, setting, composition and camera, lighting and colour, style. | `PROMPT_RECIPE` gives the directors exactly this order, in 4 to 7 sentences. |
| Adjectives don't render; concrete nouns do. | Styles and scenes are recipes ("hard on-camera flash, 24mm lens close in"), not mood words. Hype words ("stunning", "8k") are banned. |
| Frame constraints positively. | The no-logo guard now says what *is* there ("plain and unbranded, tongue labels blank") before the short hard rule. |
| Name each reference image's role and list what must not change. | Already done in `images.py`; colorway edits say "only the colours change". |
| Pick the aspect ratio for the layout. | Card art is 4:5 with the bottom quarter left calm for the headline; Multiverse is 16:9. |
| Iterate with small batches and keep the prompt fixed when comparing. | Three small runs, about $1.70 in total on Nano Banana 2. |

## 2. The look

`holiday_workshop/art_direction.py` holds the house look that every director instruction ends
with. In short: a sports-campaign image first, festive second. Motion and mid-action moments,
low hero angles, wide lenses close in, hard flash or stadium light. Two or three saturated
colours against black or one seamless colour. Real materials and grain. The holiday arrives as
one clever twist (a candy-cane race kerb, a gingerbread stadium), not as clutter.

Each product brings its own culture, so the shoes stop landing in the same generic scene. The
culture lives on each entry in `holiday_workshop/catalog/products.json` (`culture`); a few examples:

| Product | Culture the scene draws on |
|---|---|
| Suede Classic | street and b-boy culture: a breaking cypher on a snowy rooftop |
| Palermo | football terraces: floodlights, scarves, red smoke |
| Speedcat OG | motorsport: pit lane, race kerbs, tail-light streaks |
| RS-X | 80s and 90s running tech: neon indoor track, VHS colour |
| Deviate NITRO Elite 4 | marathon race day: finish tape, timing clock, confetti and snow |
| FUTURE 10 Ultimate | a floodlit stadium on a snowy night, a last-minute free kick |
| MB.06 | playground basketball in the snow, a buzzer-beater, neon graffiti |
| Desierto v3 | a snowy mountain cabin, fresh tracks in powder, a bonfire |

Art styles, palettes and Sneaker Lab scenes were rewritten the same way (see `styles.py`), and
two styles were added: `sports campaign` and `stadium action`. The ugly sweater is now shot
like a 90s fashion-magazine cover on a clashing seamless backdrop, and the snow globe like a
product shot under hard light instead of beside a fireplace.

## 3. Cards and poster

`render.py` was redesigned around sports graphics:

- Full-bleed art with a fade, and a huge condensed headline slanted forward for speed.
- A "PUMA NORTH POLE" kicker in plain type (no logo), the workflow name, and a collector number.
- Stats as match-day blocks, a slanted badge chip, and accent colour per workflow or rarity.
- The poster is a 4:5 full-bleed hero with the drop name, tagline, copy, and colorway tiles.

Fonts are bundled open-licence stand-ins (SIL OFL, licences in `holiday_workshop/fonts/`):
Anton for headlines and Barlow / Barlow Condensed, a DIN-like grotesk, for everything else.
If PUMA's licensed fonts are approved, set `FESTIVE_FONT_DIR` to a folder with `Heading.ttf`,
`Body.ttf` and optionally `Label.ttf`.

## 4. Nano Banana 2 or 2.1?

The same four text prompts and one colorway edit, on both models (one image each):

![Nano Banana 2 vs 2.1](gallery/v2/nb2-vs-nb21.jpg)

Quality is on par. 2.1 followed the brief more literally (the quilted white panels, the
gingerbread *stadium*) and drew far less of the PUMA stripe when asked for plain panels, so
Frost should send back fewer drafts; 2 packed a little more detail into the sweater. Both kept
the shoe exactly in the edit. 2.1 costs half as much ($0.0336 vs $0.067 per 1K image), so it is
now the default for every workflow. Set `FESTIVE_IMAGE_MODEL_<CHALLENGE>=gemini-3.1-flash-image`
to use Nano Banana 2 for one.

## 5. Ideas taken from Google's Creative Studio

[GoogleCloudPlatform/gcc-creative-studio](https://github.com/GoogleCloudPlatform/gcc-creative-studio)
is Google's open-source reference studio for Imagen, Veo and Gemini. Three ideas fit here:

- **Preserve / Generate edits.** Its edit templates (pose sheets, garment transfer) list what
  must not change before what to make. Colorway edits now use that split.
- **360 spin, cheaply.** Its "R2V Orbital Render" asks Veo for a 360 orbit video, which costs
  dollars per clip. Sneaker Lab instead asks Nano Banana 2.1 for ONE turntable contact sheet
  (8 views at 45-degree steps in a 2x4 grid, about 3 cents) and loops the slices into a GIF
  locally (`holiday_workshop/motion.py`). It runs after the poster; `"spin": false` skips it.
- **Structured prompt fields.** Its prompt rewriter fills subject, scene, style, photography
  and constraints fields. That matches the order `PROMPT_RECIPE` already enforces.

A free extra in the same spirit: every trading card also gets a holo-foil shine GIF.

![360 spin](../holiday_workshop/web/static/demos/sneaker_lab/spin-116a69.gif) ![Holo card](../holiday_workshop/web/static/demos/holiday_legends/card-holo-331fa1.gif)

## 6. Words in the image: comics and toy boxes

Two workflows want lettering inside the picture, which the no-text guard forbids. They pass
`TEXT_ONLY_MARKS` instead: "the only lettering is the exact words given in quotes, spelled
exactly", plus the same no-logo rule. What made the lettering reliable on Nano Banana 2.1:

- Structure first, prompt second. The comic writer returns four panels with one line of at most
  eight words each; code builds the image prompt from them, so the bubbles hold exactly the
  writer's words, in quotes, in reading order.
- Fix each character's look once ("a PM in a red cardigan with a clipboard") and repeat it for
  every panel, so the cast stays consistent across the 2x2 grid.
- Ask for one bubble per panel and say what must not appear (captions, titles, panel numbers).
- For the toy box, quote each piece of print (name, series band, slogan) and say where it goes.

Both are spins on prompts from the model launch posts: the four-panel comic that OpenAI and Google
both used to show off lettering, and the boxed "action figure starter pack" trend.

## 7. Known limits

- Nano Banana likes to draw PUMA's own marks on PUMA silhouettes. Since the kit is internal,
  Frost now accepts PUMA's own marks on PUMA products; it still sends back captions, garbled
  lettering and other companies' marks. Prompts still ask for unbranded products, so most images
  come back clean and the cards carry the real wordmark instead.
- Occasionally a person appears in a product shot (a leg in one Multiverse run).
- The images were tested on Nano Banana 2 (`gemini-3.1-flash-image`) via
  `FESTIVE_IMAGE_MODEL_<CHALLENGE>` overrides. The shipped defaults are unchanged.
