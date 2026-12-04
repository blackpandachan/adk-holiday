# Gallery

## Recorded demos (Nano Banana 2.1, refreshed 2026-12-03)

One real run of each workflow, recorded by `scripts/record_demos.py` (about 13 images, about 40 cents for the set).
The web app replays these from its **Demo** buttons, so anyone can watch a run without a key.

| | |
|---|---|
| ![Office Holiday Comic](../../holiday_workshop/web/static/demos/holiday_comic/comic-page-4efa22.jpg) | ![Holiday Action Figure](../../holiday_workshop/web/static/demos/action_figure/figure-card-7b4a3e.jpg) |
| **New:** Office Holiday Comic. Tinsel writes four panels, Jingle sets the look, and Nano Banana 2.1 draws and letters the page | Holiday Action Figure: a corgi photo turned into Biscuit Blitz, with the owner's flair (antlers, scarf, gold high-tops), slogan and box colours. Re-recorded 2026-12-03 so the head and body face the same way |
| ![Trading card](../../holiday_workshop/web/static/demos/holiday_legends/card-331fa1.jpg) | ![Design Studio poster](../../holiday_workshop/web/static/demos/sneaker_lab/poster-116a69.jpg) |
| Make Your Own Card: the quiz turns an IT help-desk owl into Comet Kowalski, a playable Epic Frost card | North Pole Design Studio: the Speedcat campaign poster |
| ![Ugly sweater](../../holiday_workshop/web/static/demos/ugly_sweater/card-5a7880.jpg) | ![Snow globe](../../holiday_workshop/web/static/demos/snow_globe/card-35dfb2.jpg) |
| Ugly Sweater Championship: Frost's favourite, worn by a corgi | Snow Globe Maker: a Palermo in a floodlit stadium |

| ![Multiverse](../../holiday_workshop/web/static/demos/multiverse/card-f842fc.jpg) | ![Santa's Gift Check](../../holiday_workshop/web/static/demos/nice_list/scene-7d508e.jpg) |
|---|---|
| The PUMA Multiverse: an RS-X at the Gingerbread Kingdom's sprint track | **New:** Santa's Gift Check. Christmas Eve at the ice rink: a naughty yeti, a nice Maya and a penguin who made it right, judged from the story and the picture |

### Motion (all drawn locally from the run's images, except the spin's one contact sheet)

| | | |
|---|---|---|
| ![Panels](../../holiday_workshop/web/static/demos/holiday_comic/panels-4efa22.gif) | ![Unboxing](../../holiday_workshop/web/static/demos/action_figure/unboxing-7b4a3e.gif) | ![Spin](../../holiday_workshop/web/static/demos/sneaker_lab/spin-116a69.gif) |
| Comic, panel by panel | Action figure unboxing | 360 spin from one 12-view sheet |
| ![Holo](../../holiday_workshop/web/static/demos/holiday_legends/card-holo-331fa1.gif) | ![Shake](../../holiday_workshop/web/static/demos/snow_globe/shake-35dfb2.gif) | ![Stamp](../../holiday_workshop/web/static/demos/ugly_sweater/score-stamp-5a7880.gif) |
| Holo card | Snow globe shake | Frost's ugliness stamp |
| ![Santa's list](../../holiday_workshop/web/static/demos/nice_list/santas-list-7d508e.gif) | | |
| Santa's list, checked twice and stamped | | |

## The workshop, start to finish

Captured by `scripts/screenshots.py` in the order a first-time user meets each screen. It replays
the recorded demos above, so it is free and needs no key: `uv run python scripts/screenshots.py`.

### 1. Arriving

| | |
|---|---|
| ![Workshop](ui/01-workshop-202612041919.jpg) | ![Advent calendar](ui/02-advent-calendar-202612041919.jpg) |
| **Workshop**: every workflow with Make one and Demo buttons, plus the presenter tour | **24 Days of AI**: each door opens a workflow with a preset filled in |

### 2. A workflow page

| | |
|---|---|
| ![Workflow page and tips](ui/03-workflow-page-and-tips-202612041919.jpg) | ![Run in progress](ui/04-run-in-progress-202612041919.jpg) |
| **Before you run**: the form with a ? tip on every field, the idle agent graph and "How does this work?" | **While it runs**: graph nodes turn red as they finish and gold for what runs next; the timeline names each elf and its time |
| ![Result](ui/05-result-and-downloads-202612041919.jpg) | ![Behind the AI](ui/06-behind-the-ai-202612041919.jpg) |
| **The result**: the poster, its GIFs, every image and a download button for each | **Behind the AI**: the ADK pattern, the steps and the structured output of every node |
| ![Your pick](ui/08-ugly-sweater-your-pick-202612041919.jpg) | ![Saved run](ui/20-saved-run-replay-202612041919.jpg) |
| **Human in the loop**: Frost scores three designs and waits for your pick; nothing is spent until you choose | **A saved run**: reopened from Runs & traces, with a link straight to the session in `adk web` |

### 3. Every workflow, finished (full pages)

| | | |
|---|---|---|
| ![Design Studio](ui/07-design-studio-full-run-202612041919.jpg) | ![Ugly Sweater](ui/09-ugly-sweater-full-run-202612041919.jpg) | ![Trading Cards](ui/10-holiday-legends-full-run-202612041919.jpg) |
| North Pole Design Studio | Ugly Sweater Championship | Make Your Own Card |
| ![Action Figure](ui/11-action-figure-full-run-202612041919.jpg) | ![Comic](ui/12-holiday-comic-full-run-202612041919.jpg) | ![Snow Globe](ui/13-snow-globe-full-run-202612041919.jpg) |
| Holiday Action Figure | Office Holiday Comic | Snow Globe Maker |
| ![Multiverse](ui/14-multiverse-full-run-202612041919.jpg) | ![Gift Check](ui/15-nice-list-full-run-202612041919.jpg) | ![Photo Booth](ui/17-photo-booth-full-run-202612041919.jpg) |
| The PUMA Multiverse (router to 12 universe directors) | Santa's Gift Check (story, picture, Decisions API) | Elf Photo Booth: an office photo plus a corgi photo, composed into one edit |

### 3b. Your photos

| | |
|---|---|
| ![Photo tiles](ui/16-your-photos-202612041919.jpg) | ![Edit again](ui/18-photo-booth-edit-again-202612041919.jpg) |
| **Photo tiles**: one per image the workflow can use (here the star and the place); each says what the model will do with it | **Edit this again**: any result opens in the Photo Booth with the image already loaded |

### 4. Afterwards, and help

| | |
|---|---|
| ![Runs and traces](ui/19-runs-and-traces-202612041919.jpg) | ![Gallery](ui/21-gallery-202612041919.jpg) |
| **Runs & traces**: every run on this computer, the recorded demos and the `adk web` command | **Gallery**: everything you have made, with downloads |
| ![Help and FAQ](ui/22-help-and-faq-202612041919.jpg) | ![Presenter tour](ui/23-presenter-tour-202612041919.jpg) |
| **Help & FAQ**: how it works, every pane explained, the elves and common questions | **Presenter tour**: every demo back to back; arrow keys, space and Esc |

### 5. On a phone, and in ADK's own dev UI

| | | |
|---|---|---|
| ![Phone home](ui/24-phone-home-202612041919.jpg) | ![Phone result](ui/25-phone-result-202612041919.jpg) | ![ADK dev UI](ui/adk-dev-ui.jpg) |
| Home on a phone | A result on a phone | A web-app run opened in `adk web` (events, state, artifacts). Captured by hand |

## Santa's Gift Check (2026-12-04)

Every image here comes from one real run (the recorded demo): story by Flash-Lite, scene by Nano
Banana 2.1, then one Gemini Decisions API request checks all three characters against Santa's
three rules from the story and the picture, and picks each one's gift. How it works and the full
story are in the [README](../../README.md#santas-gift-check-gemini-decisions-api).

| | |
|---|---|
| ![Scene](../../holiday_workshop/web/static/demos/nice_list/scene-7d508e.jpg) | ![Santa's list](../../holiday_workshop/web/static/demos/nice_list/santas-list-7d508e.gif) |
| The scene, as delivered (no ratings on it): Maya ties the penguin's snow fort with her scarf, Yeti-Gus topples the cups | Santa's list: Yeti-Gus naughty (95% mischief, letter notwithstanding), Maya nice, Pip made it right (a "?" close call) |
| ![List sheet](../../holiday_workshop/web/static/demos/nice_list/santas-list-7d508e.jpg) | |
| Every probability behind the list, and the score against the secret briefs: verdicts 3 of 3, gifts 3 of 3 | |

The whole run in the app, with the agent graph, the probabilities and the route it picked:
[full page](ui/15-nice-list-full-run-202612041919.jpg).

## Your photos: edits and composition

Real Nano Banana 2.1 runs from `scripts/photo_samples.py` and the recorded Photo Booth demo
(7 images, about 24 cents). The two input photos in [photos/inputs](photos/inputs) are
AI-generated stand-ins for phone snapshots, so the repo holds no real person or pet.

| Inputs | | |
|---|---|---|
| ![Corgi](photos/inputs/corgi.jpg) | ![Office](photos/inputs/office.jpg) | |
| `corgi.jpg` | `office.jpg` | |

| | |
|---|---|
| ![Santa hat edit](photos/booth-santa-hat-before-after-1-20261203.jpg) | ![Edited again](photos/booth-santa-hat-again-before-after-1-20261203.jpg) |
| **Photo Booth, edit**: preset "santa hat" on the corgi photo. Everything else stays put | **Edit again**: the result, sent back with "now make it a snowy night with warm string lights" |
| ![Sleigh](../../holiday_workshop/web/static/demos/photo_booth/before-after-1-9ac48f.jpg) | ![Trading card](photos/legends-corgi-office-card-20261203.jpg) |
| **Photo Booth, composition**: office photo + corgi photo + "put the dog in a tiny sleigh pulled by staplers" | **Make Your Own Card**: the corgi as the star, the office as the place, the quiz's fox riding along |
| ![Snow globe](photos/globe-corgi-office-globe-20261203.jpg) | ![Sweater](photos/sweater-corgi-card-20261203.jpg) |
| **Snow Globe**: a Speedcat, the corgi as a figurine and the office as the diorama (three images in one) | **Ugly Sweater**: the corgi models the winning sweater |

| Wipe GIFs (drawn locally) | | |
|---|---|---|
| ![Wipe](photos/booth-santa-hat-wipe-1-20261203.gif) | ![Wipe again](photos/booth-santa-hat-again-wipe-1-20261203.gif) | ![Sleigh wipe](../../holiday_workshop/web/static/demos/photo_booth/wipe-1-9ac48f.gif) |

How it works: each workflow declares photo slots in `PHOTO_SLOTS` (`holiday_workshop/photos.py`).
The provider puts the images first and opens the prompt with one line per image, such as
`- Image 1: The STAR: a person, pet or toy. Keep their face, markings and likeness...`, then
`- Task: ...`, as Google's consistent-imagery notebook does. Edits send no aspect ratio, so the
result keeps the photo's shape.

## The PUMA catalog (2026-12-02)

18 real products from us.puma.com, each with its packshot bundled in `holiday_workshop/catalog/images/`.

![The 18 products](catalog/contact-sheet.jpg)

| | |
|---|---|
| ![Live runs on new products](catalog/live-runs-20261203.jpg) | ![Product picker](catalog/ui-product-picker.jpg) |
| Live runs (2026-12-03): an MB.06 on a gingerbread court, a Desierto boot in the product team's snow globe, a Deviate NITRO Elite 4 from the Design Studio | The product picker: packshot, colorway as sold and a puma.com link |

## Brand refresh (2026-12-02): before and after

New art direction, prompts and card design (see [docs/art-direction.md](../art-direction.md)),
generated on Nano Banana 2. Left is the original run, right is the refresh. The current look is
the recorded demos at the top of this page.

| | |
|---|---|
| ![Trading card](v2/compare-trading-card.jpg) | ![Ugly sweater](v2/compare-ugly-sweater-card.jpg) |
| ![Snow globe](v2/compare-snow-globe-card.jpg) | ![Design Studio card](v2/compare-design-studio-card.jpg) |
| ![Poster](v2/compare-design-studio-poster.jpg) | ![Multiverse](v2/compare-multiverse-card.jpg) |

## Creatures of the North Pole card game (Series 2, 2026-12-02)

Screenshots and recordings from real runs on Nano Banana 2.1. Packs are free to open because the
25-card set's art is painted once and committed; only an Alt Art pull or a custom card paints a new
image. Every GIF here is drawn locally from the cards. Rules and economy are in
[docs/card-game.md](../card-game.md).

| | |
|---|---|
| ![Pack opening](cards/pack-opening.gif) | ![Mythic reveal](cards/reveal-mythic-midnight.gif) |
| A real pack: five cards flip one at a time, best last | Midnight, the Mythic PUMA black cat, in prism foil |
| ![Showdown replay](cards/showdown-replay.gif) | ![Custom card](cards/custom-card-holo.gif) |
| A 3 v 3 Snowball Showdown against The Yeti | A quiz-made card: Ledger Lumi, an Epic snowy owl |

### Opening packs

| | |
|---|---|
| ![Packs](cards/ui-packs.jpg) | ![Reveal](cards/ui-reveal.jpg) |
| The foil pack, tickets, pity counter and odds | A Legendary reveal mid-pack |
| ![Pack summary](cards/ui-pack-summary.jpg) | ![Card detail](cards/ui-card-detail.jpg) |
| The pack summary: new cards, and dupes to merge or melt | Card detail: stats, ability, grade, merge, melt, trade |

### Binder, finishes and condition

| | |
|---|---|
| ![Binder](cards/ui-binder.jpg) | ![Phone](cards/ui-phone.jpg) |
| The binder: score, showcase and the set grid | The binder on a phone |
| ![Finishes](cards/finishes.jpg) | ![Condition grades](cards/condition-grades.jpg) |
| Finishes: normal, holo, gold and prism | Condition grades 10, 7, 4 and 1 with visible wear |

### Snowball Showdown and the bosses

| | |
|---|---|
| ![Pick a team](cards/ui-showdown-pick.jpg) | ![Arena](cards/ui-showdown.jpg) |
| Pick a rival and up to three cards | The arena against The Yeti, turn 3 |
| ![Result](cards/ui-showdown-result.jpg) | ![How to play](cards/ui-how-to-play.jpg) |
| The result: XP, snowflakes, a ticket and a badge | How to play: the rules in plain words |

![The four bosses](cards/bosses.jpg)

The four Gauntlet bosses. Beat each one to win its Secret card.

### Make your own card

| | |
|---|---|
| ![Quiz](cards/ui-quiz.jpg) | ![Custom card result](cards/ui-custom-card.jpg) |
| Five questions pick your House and Ability | The printed card, with a rolled Rarity and Rating |
