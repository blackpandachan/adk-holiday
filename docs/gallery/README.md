# Gallery

## Recorded demos (2026-12-02, Nano Banana 2.1)

One real run of each workflow, recorded by `scripts/record_demos.py` (11 images, about 37 cents).
The web app replays these from its **Demo** buttons, so anyone can watch a run without a key.

| | |
|---|---|
| ![Office Holiday Comic](../../forever_festive/web/static/demos/holiday_comic/comic-page.jpg) | ![Holiday Action Figure](../../forever_festive/web/static/demos/action_figure/figure-card.jpg) |
| **New:** Office Holiday Comic. Tinsel writes four panels, Jingle sets the look, and Nano Banana 2.1 draws and letters the page | **New:** Holiday Action Figure. Captain Cocoa of the IT help desk, boxed with three accessories |
| ![Trading card](../../forever_festive/web/static/demos/holiday_legends/card.jpg) | ![Design Studio poster](../../forever_festive/web/static/demos/sneaker_lab/poster.jpg) |
| Holiday Trading Cards: an Epic IT help-desk hero | North Pole Design Studio: the Speedcat campaign poster |
| ![Ugly sweater](../../forever_festive/web/static/demos/ugly_sweater/card.jpg) | ![Snow globe](../../forever_festive/web/static/demos/snow_globe/card.jpg) |
| Ugly Sweater Championship: Frost's favourite, worn by a corgi | Snow Globe Maker: a Palermo in a floodlit stadium |

![Multiverse](../../forever_festive/web/static/demos/multiverse/card.jpg)

The PUMA Multiverse: an RS-X at the Gingerbread Kingdom's sprint track.

### Motion (all drawn locally from the run's images, except the spin's one contact sheet)

| | | |
|---|---|---|
| ![Panels](../../forever_festive/web/static/demos/holiday_comic/panels.gif) | ![Unboxing](../../forever_festive/web/static/demos/action_figure/unboxing.gif) | ![Spin](../../forever_festive/web/static/demos/sneaker_lab/spin.gif) |
| Comic, panel by panel | Action figure unboxing | 360 spin from one 12-view sheet |
| ![Holo](../../forever_festive/web/static/demos/holiday_legends/card-holo.gif) | ![Shake](../../forever_festive/web/static/demos/snow_globe/shake.gif) | ![Stamp](../../forever_festive/web/static/demos/ugly_sweater/score-stamp.gif) |
| Holo card | Snow globe shake | Frost's ugliness stamp |

## The workshop, start to finish

Captured by `scripts/screenshots.py` in the order a first-time user meets each screen. It replays
the recorded demos above, so it is free and needs no key: `uv run python scripts/screenshots.py`.

### 1. Arriving

| | |
|---|---|
| ![Workshop](ui/01-workshop.jpg) | ![Advent calendar](ui/02-advent-calendar.jpg) |
| **Workshop**: every workflow with Make one and Demo buttons, plus the presenter tour | **24 Days of AI**: each door opens a workflow with a preset filled in |

### 2. A workflow page

| | |
|---|---|
| ![Workflow page and tips](ui/03-workflow-page-and-tips.jpg) | ![Run in progress](ui/04-run-in-progress.jpg) |
| **Before you run**: the form with a ? tip on every field, the idle agent graph and "How does this work?" | **While it runs**: graph nodes turn red as they finish and gold for what runs next; the timeline names each elf and its time |
| ![Result](ui/05-result-and-downloads.jpg) | ![Behind the AI](ui/06-behind-the-ai.jpg) |
| **The result**: the poster, its GIFs, every image and a download button for each | **Behind the AI**: the ADK pattern, the steps and the structured output of every node |
| ![Your pick](ui/08-ugly-sweater-your-pick.jpg) | ![Saved run](ui/16-saved-run-replay.jpg) |
| **Human in the loop**: Frost scores three designs and waits for your pick; nothing is spent until you choose | **A saved run**: reopened from Runs & traces, with a link straight to the session in `adk web` |

### 3. Every workflow, finished (full pages)

| | | |
|---|---|---|
| ![Design Studio](ui/07-design-studio-full-run.jpg) | ![Ugly Sweater](ui/09-ugly-sweater-full-run.jpg) | ![Trading Cards](ui/10-holiday-legends-full-run.jpg) |
| North Pole Design Studio | Ugly Sweater Championship | Holiday Trading Cards |
| ![Action Figure](ui/11-action-figure-full-run.jpg) | ![Comic](ui/12-holiday-comic-full-run.jpg) | ![Snow Globe](ui/13-snow-globe-full-run.jpg) |
| Holiday Action Figure | Office Holiday Comic | Snow Globe Maker |
| ![Multiverse](ui/14-multiverse-full-run.jpg) | | |
| The PUMA Multiverse (router to 12 universe directors) | | |

### 4. Afterwards, and help

| | |
|---|---|
| ![Runs and traces](ui/15-runs-and-traces.jpg) | ![Gallery](ui/17-gallery.jpg) |
| **Runs & traces**: every run on this computer, the recorded demos and the `adk web` command | **Gallery**: everything you have made, with downloads |
| ![Help and FAQ](ui/18-help-and-faq.jpg) | ![Presenter tour](ui/19-presenter-tour.jpg) |
| **Help & FAQ**: how it works, every pane explained, the elves and common questions | **Presenter tour**: every demo back to back; arrow keys, space and Esc |

### 5. On a phone, and in ADK's own dev UI

| | | |
|---|---|---|
| ![Phone home](ui/20-phone-home.jpg) | ![Phone result](ui/21-phone-result.jpg) | ![ADK dev UI](ui/adk-dev-ui.jpg) |
| Home on a phone | A result on a phone | A web-app run opened in `adk web` (events, state, artifacts). Captured by hand |

## Brand refresh (2026-12-02): before and after

New art direction, prompts and card design (see [docs/art-direction.md](../art-direction.md)),
generated on Nano Banana 2. Left is the original run, right is the refresh. The current look is
the recorded demos at the top of this page.

| | |
|---|---|
| ![Trading card](v2/compare-trading-card.jpg) | ![Ugly sweater](v2/compare-ugly-sweater-card.jpg) |
| ![Snow globe](v2/compare-snow-globe-card.jpg) | ![Design Studio card](v2/compare-design-studio-card.jpg) |
| ![Poster](v2/compare-design-studio-poster.jpg) | ![Multiverse](v2/compare-multiverse-card.jpg) |

## Holiday Legends card game (2026-12-02)

Live run: one daily pack (3 images on Nano Banana 2.1, about 10 cents) and a showdown against a
boss (text only). Every GIF here is drawn locally from the cards, for free. Details in
[docs/card-game.md](../card-game.md).

| | |
|---|---|
| ![Pack opening](cards/pack-opening.gif) | ![Showdown replay](cards/showdown-replay.gif) |
| A pack opening: rarest card flips last | Snowball Showdown replay vs Befana |
| ![Mythic reveal](cards/reveal-mythic-krampus.gif) | ![Legendary reveal](cards/reveal-legendary.gif) |
| Mythic flip reveal with prism foil | Legendary flip reveal with gold foil |

![The North Pole Bosses](cards/bosses.jpg)

The four North Pole Bosses (art made once by `scripts/make_boss_art.py`, 4 images).

| | |
|---|---|
| ![Binder](cards/ui-binder.jpg) | ![Pack reveal](cards/ui-pack-reveal.jpg) |
| The binder: set slots, houses, record | Opening a pack: click to flip |
| ![Pick a rival](cards/ui-showdown-pick.jpg) | ![Showdown](cards/ui-showdown.jpg) |
| Pick your card and a rival | The arena: call stats, Frost commentates |
| ![Card detail](cards/ui-card-detail.jpg) | ![How it works](cards/ui-how-it-works.jpg) |
| Card detail: download the card file to trade | Rules and Behind the AI |

| | | | |
|---|---|---|---|
| ![Holly Sprint](cards/card-holly-sprint.jpg) | ![Pixel Prancer](cards/card-pixel-prancer.jpg) | ![Sterling Snow](cards/card-sterling-snow.jpg) | ![Phone](cards/ui-phone.jpg) |
| Legendary, Ember house | Legendary, Frost house | Common, Tinsel house | The binder on a phone |
