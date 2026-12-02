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

## The workshop web app

Captured by `scripts/screenshots.py`, which replays the demos above (free, no model calls).

| | |
|---|---|
| ![Workshop](ui/01-workshop.jpg) | ![Advent calendar](ui/02-advent-calendar.jpg) |
| Workshop: every workflow with Make and Demo buttons | 24 Days of AI: each door is a preset |
| ![Comic run](ui/06-holiday-comic.jpg) | ![Action figure run](ui/04-action-figure.jpg) |
| A comic run with Behind the AI open | Action figure: designer and copywriter in parallel, one image |
| ![Trading card run](ui/03-holiday-legends.jpg) | ![Design Studio run](ui/05-sneaker-lab.jpg) |
| Trading Cards: portrait, stats and lore in parallel | Design Studio: review loop, colorways, poster and spin |
| ![Sweater pick](ui/09-ugly-sweater-pick.jpg) | ![Runs and traces](ui/11-runs-and-traces.jpg) |
| Ugly Sweater: Frost's scores, you pick | Runs & traces: replay any run, or open it in `adk web` |
| ![Presenter tour](ui/12-presenter-tour.jpg) | ![ADK dev UI](ui/14-adk-dev-ui.jpg) |
| Presenter tour: every demo back to back, the agent graph lighting up | A web-app run opened in `adk web` (events, state, artifacts) |

![Phone](ui/13-phone.jpg)

## Brand refresh (2026-12-02): before and after

New art direction, prompts and card design (see [docs/art-direction.md](../art-direction.md)),
generated on Nano Banana 2. Left is the original run, right is the refresh.

| | |
|---|---|
| ![Trading card](v2/compare-trading-card.jpg) | ![Ugly sweater](v2/compare-ugly-sweater-card.jpg) |
| ![Snow globe](v2/compare-snow-globe-card.jpg) | ![Design Studio card](v2/compare-design-studio-card.jpg) |
| ![Poster](v2/compare-design-studio-poster.jpg) | ![Multiverse](v2/compare-multiverse-card.jpg) |

### Motion extras

| | |
|---|---|
| ![360 spin](v2/sneaker-spin.gif) | ![Colorway cycle](v2/sneaker-colorways.gif) |
| Sneaker Lab 360 spin: one 12-view turntable image (about 3 cents), aligned and looped | Colorway cycle from the campaign images (free) |
| ![Snow globe shake](v2/snow-globe-shake.gif) | ![Score stamp](v2/ugly-sweater-stamp.gif) |
| Snow globe shake (free) | Frost's ugliness stamp (free) |
| ![Push-in](v2/multiverse-push-in.gif) | ![Holo card](v2/trading-card-holo.gif) |
| Multiverse push-in with snowfall (free) | Holo shine on every trading card (free) |

## Real outputs

From one live run of all five workflows on 2026-12-02 (8 images, about 24 cents), unedited apart
from resizing to JPEG.

| | |
|---|---|
| ![Design Studio poster](samples/design-studio-poster.jpg) | ![Design Studio card](samples/design-studio-card.jpg) |
| North Pole Design Studio: the campaign poster (hero + two colorway edits + Tinsel's copy) and the hero card | |
| ![Trading card](samples/trading-card.jpg) | ![Multiverse card](samples/multiverse-card.jpg) |
| Holiday Trading Cards: a Spreadsheet Elf from Finance | The PUMA Multiverse: an RS-X at the Gingerbread Kingdom gates |
| ![Ugly sweater](samples/ugly-sweater-card.jpg) | ![Snow globe](samples/snow-globe-card.jpg) |
| Ugly Sweater Championship: Frost's 9/10 favourite, worn by a corgi | Snow Globe Maker: the IT help desk party |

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
