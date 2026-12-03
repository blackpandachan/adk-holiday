# Creatures of the North Pole: the card game

A collectible card game that runs entirely on your own machine, built on the workshop's ADK
workflows. Open it from the workshop (**🃏 Card game**) or go straight to
<http://127.0.0.1:8080/cards.html>. The **How to play** tab answers every rules question with
the live numbers from `holiday_workshop/cards/game.py`.

![Pack opening](gallery/cards/pack-opening.gif)

## The set

Series 2 has 25 numbered creatures, six per House plus **#25 Midnight, the Mythic PUMA black
cat**, and four secret rares: the North Pole Bosses (#26 The Yeti, #27 Befana, #28 Jack Frost,
#29 Krampus). Each creature is fixed in `cards/sets.py`: name, species, House, rarity, Rating,
ability and the brief that painted its base art once (`scripts/make_legend_art.py`, about 85
cents for all 25). The art ships in `cards/assets/legends/`, so packs cost nothing to print.

| Rip a pack | One card at a time | Your binder |
|---|---|---|
| ![Packs](gallery/cards/ui-packs.jpg) | ![Reveal](gallery/cards/ui-reveal.jpg) | ![Binder](gallery/cards/ui-binder.jpg) |
| **Showdown** | **Make your own card** | **Card detail** |
| ![Showdown](gallery/cards/ui-showdown.jpg) | ![Custom card](gallery/cards/ui-custom-card.jpg) | ![Card detail](gallery/cards/ui-card-detail.jpg) |

Finishes (Normal, Holo, Gold Foil, Prism) and condition you can see (Gem Mint 10, Excellent 7,
Played 4, Chewed by a reindeer 1):

![Finishes](gallery/cards/finishes.jpg)
![Condition grades](gallery/cards/condition-grades.jpg)

![Mythic reveal](gallery/cards/reveal-mythic-midnight.gif) ![Showdown replay](gallery/cards/showdown-replay.gif)

## How it plays

| | |
|---|---|
| **Rating** | One number sums a card up, like a sports game's overall. Rarity sets the range (Common 52-60, Rare 61-69, Epic 70-77, Legendary 78-85, Mythic 86-92, Secret 86-94); each level adds +2. |
| **Stats** | Derived from the Rating and the House, never invented: **Cheer** (hit points) = Rating × 0.8 × house, **Throw** (damage) = Rating × 0.38 × house, **Dash** (who goes first) = Rating × 0.85 × house. |
| **Houses** | 🔥 Ember melts ❄️ Frost, Frost freezes 🌲 Evergreen, Evergreen outlasts ✨ Tinsel, Tinsel outshines Ember: ×1.5 damage. Ember hits hardest and breaks easiest, Evergreen has the most Cheer, Tinsel is fastest, Frost is balanced. |
| **Abilities** | Ten, one per card, once per fight: Blizzard, Deep Freeze, Hot Cocoa, Gift Wrap, Rally, Pounce, Tinsel Trap, Avalanche, Snow Angel, Sleigh Dash. |
| **Packs** | One ticket, five cards revealed one at a time, best last. The last card is Rare or better (Legendary 16%, Mythic 3.5%, Secret 1.5%), and a pity timer guarantees a Legendary or better at least once every 10 packs. |
| **Finish** | Normal, Holo, Gold Foil, Prism, or (Legendary and up, 35%) a one-of-a-kind **Alt Art** painted for you in a new style: the only time a pack makes an image. Finish never changes battle power. |
| **Condition** | Each card rolls a grade from Gem Mint 10 down to 1, and you can see it: whitened corners, scratches, creases, smudges, coffee rings, torn notches, water damage. Snowflakes polish a card up to 9. |
| **Tickets** | 3 to start, 1 free every day, 1 per friendly win (3 a day), 1 per Gauntlet boss, 1 for your first trade-in each day, 2 for finishing a House, or 100 snowflakes. |
| **Duplicates** | Merge (+60 XP, the better finish and grade survive), melt into snowflakes, or trade. |
| **Levels** | 1 to 5 from XP (battles and merges). +2 Rating per level. |
| **Binder score** | Your best copy of each card: rarity points × finish × condition, plus levels, House and full-set bonuses. Ranks run from Snowflake to North Pole Legend. Share a poster of your showcase. |
| **Your own card** | A five-question quiz: three answers vote for your House, one picks the ability, one picks the spirit animal that stars on the card (or add your photo). Rarity and Rating are rolled, with a 1 in 25 lucky god roll (+10 Rating, Prism). One image, about 3 cents. |
| **Trading** | Trade away a card and it downloads as a PNG with its data, condition, level, owner history and (for Alt Art and custom cards) its painted art inside. Edited files fail the mint seal. |

## Snowball Showdown

Three cards a side. Each turn you **Throw**, use your **Ability** or **Switch**; the rival's AI
coach picks at the same time. Switches go first, then the faster card. Damage is the Throw, ×1.5
for a House advantage, with 1 in 10 critical throws. Snow all three rival cards to win.
Friendly matches face a wild team near your strength, your traded cards or one boss with two
creatures from its House. **The Gauntlet** is all four bosses in a row with a gift between fights
(heal, revive, +Throw, +Dash, lucky crits or double abilities). Each boss beaten pays a ticket;
the first win over a boss adds its Secret card to your binder.

## ADK patterns

| Workflow | Graph | Patterns |
|---|---|---|
| `card_pack` | intake → (printer 1 \| ... \| printer 5) → join → assemble → announcer → finish | rolls in plain Python before any model call, parallel fan-out to five printers where only an Alt Art pull calls the image model, `JoinNode`, an LLM announcer with structured output, local state (the binder) |
| `snowball_showdown` | intake → turn (`RequestInput`) → rival coach → resolve → back to turn, or → gift (`RequestInput`) → turn, or → wrap → commentator → finale | a **graph loop** (routed back-edges), human-in-the-loop `RequestInput` every turn with distinct interrupt ids, an agent opponent with structured output, seeded deterministic rules, no image spend |
| `holiday_legends` | intake (quiz scoring) → character director → (portrait \| lore) → join → assemble | deterministic scoring and RNG before any model call, parallel fan-out, `JoinNode`, optional labelled photo references |

All three run in the web app with the live timeline and "Behind the AI", and in the ADK dev UI:

```bash
uv run adk web agents      # pick card_pack, snowball_showdown or holiday_legends
```

In `adk web`, send `{}` to `card_pack`. For `snowball_showdown` send `{"opponent": "krampus"}`
(or `random`, `binder`, another boss id) or `{"mode": "gauntlet"}`, then reply each turn with
`throw`, `ability` or `switch 2`. Attach a card PNG to put that card on your team.

## Code

- `holiday_workshop/cards/sets.py` the set list and the ten abilities
- `holiday_workshop/cards/game.py` rules: Rating, stats, houses, packs, grades, quiz, battle turns
- `holiday_workshop/cards/binder.py` the local binder, the economy, card files and the mint seal
- `holiday_workshop/cards/fx.py` card face, finishes, condition wear, card back, GIFs and the poster
- `holiday_workshop/cards/art.py`, `bosses.py` art prompts and the four bosses
- `holiday_workshop/workflows/card_pack.py`, `snowball_showdown.py`, `holiday_legends.py` the workflows
- `holiday_workshop/web/cards_api.py`, `web/static/cards.*` the game page

The binder lives in `out/binder/` (or `$FESTIVE_OUTPUT_DIR/binder/`). Delete it to start over.
A Series 1 binder is converted automatically: old cards become custom Series 2 cards.
