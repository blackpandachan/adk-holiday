# Holiday Legends: the card game

Holiday Trading Cards grew into a small collectible card game that runs entirely on your own
machine. Open packs, fill a binder, trade card files with coworkers and battle in a Snowball
Showdown. Open it from the workshop (**🃏 Holiday Legends card game**) or go straight to
<http://127.0.0.1:8080/cards.html>.

![Pack opening](gallery/cards/pack-opening.gif)

## How it plays

| | |
|---|---|
| **Houses** | Every archetype belongs to one of four houses, which beat each other in a cycle: 🔥 Ember melts ❄️ Frost, Frost freezes 🌲 Evergreen, Evergreen outlasts ✨ Tinsel, Tinsel outshines Ember. The house with the edge gets +8 per round. |
| **Rarity** | Common, Rare, Epic, Legendary, Mythic (40/30/17/10/3%). Rarity sets the stat budget (200 to 280 points), so rarer cards are stronger but a lucky Common still wins rounds. |
| **Foil** | Matte glint, holo, gold foil or prism foil by rarity, on every card's foil GIF and in the binder's tilt effect. |
| **Packs** | Three cards, the third always Rare or better. One daily pack (seeded by date and your collector name), boosters any time. About 10 cents. |
| **Binder** | Series 1 has 12 archetype slots to fill, plus your record, badges and recent showdowns. |
| **Trading** | Every card PNG carries its own card data and a mint seal. Download it, send it in chat, and your coworker drops it on the Trade tab. Edited files or over-budget stats are confiscated by Krampus. |
| **Snowball Showdown** | Best of three. You call rounds 1 and 3 (pick a stat), the rival's AI coach calls round 2. Each round: stat + snow-flurry roll (1-12) + house edge, plus a once-per-match special (+15). Frost commentates. A replay GIF is drawn locally. |
| **Bosses** | Krampus (Audit), Jack Frost (Facilities), the Yeti (Logistics) and Befana (Gifting). Beat one to win their card; beat all four for **North Pole Champion**. |

Every Holiday Trading Card made in the workshop lands in the binder too, with its house and
balanced stats.

## ADK patterns

| Workflow | Graph | Patterns |
|---|---|---|
| `card_pack` | intake → pack writer → (portrait 1 \| 2 \| 3) → join → assemble | rolls in plain Python before any model call, ONE structured call writes three cards, parallel fan-out to three image nodes, `JoinNode`, local state (the binder) |
| `snowball_showdown` | intake → call → (you: `RequestInput` \| rival coach agent) → resolve → commentator → scoreboard → back to call, or finale | a **graph loop** (a routed back-edge, bounded by the scoreboard), human-in-the-loop `RequestInput` each round with distinct interrupt ids, an agent opponent with structured output, seeded deterministic rules, no image spend |

Both run in the web app with the live timeline and "Behind the AI", and in the ADK dev UI:

```bash
uv run adk web agents      # pick card_pack or snowball_showdown
```

In `adk web`, send `{"pack": "booster"}` to `card_pack`. For `snowball_showdown` send
`{"opponent": "krampus"}` (or `jack_frost`, `the_yeti`, `befana`, `random`, or a card id), then
reply to each round with `spirit`, `speed`, `wrapping` or `aim`, adding `special` once. Attach a
card PNG to play with that card. The Trace and Events tabs show every node, model call and
state change.

## Code

- `forever_festive/cards/game.py` rules: houses, rarity budgets, stat balancing, round resolution
- `forever_festive/cards/binder.py` the local binder, card files (PNG text chunk) and mint seal
- `forever_festive/cards/fx.py` card face, card back, foil GIFs, flip reveal, pack opening, showdown replay
- `forever_festive/cards/bosses.py` the four bosses; art in `cards/assets/bosses/` from `scripts/make_boss_art.py`
- `forever_festive/workflows/card_pack.py`, `snowball_showdown.py` the two ADK workflows
- `forever_festive/web/cards_api.py`, `web/static/cards.*` the game page

The binder lives in `out/binder/` (or `$FESTIVE_OUTPUT_DIR/binder/`). Delete it to start over.
