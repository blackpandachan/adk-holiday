"""Holiday Legends, Series 2: the rules. Pure Python, no model calls, deterministic when seeded.

The whole ruleset in one screen (the How to play tab says the same in plain words):

RATING   Every card has one Rating (like a sports game's overall). Rarity sets the range
         (Common 52-60 ... Mythic 86-92, Secret 86-94); each Level adds +2.
HOUSE    Sets the *shape* of the stats and the type matchup. Ember melts Frost, Frost freezes
         Evergreen, Evergreen outlasts Tinsel, Tinsel outshines Ember: x1.5 damage
         ("super effective").
STATS    CHEER = how many snowballs it can take (its hit points)
         THROW = damage per snowball
         DASH  = who throws first
         Cheer = Rating x 0.8 x house Cheer, Throw = Rating x 0.38 x house Throw,
         Dash = Rating x 0.85 x house Dash.
ABILITY  One per card, once per fight (see sets.ABILITIES).
LEVELS   1-5 from XP (battles and merged duplicates). +2 Rating per level.
VARIANT  Normal, Holo, Gold Foil, Prism, Alt Art: looks and binder score only, never battle power.
GRADE    Condition 1-10 rolled when the pack is opened, with visible wear. Binder score only.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Literal

from pydantic import BaseModel, Field

from .sets import ABILITIES, LEGENDS, SET_SIZE

RARITIES = ["Common", "Rare", "Epic", "Legendary", "Mythic", "Secret"]
RATING_RANGE = {"Common": (52, 60), "Rare": (61, 69), "Epic": (70, 77), "Legendary": (78, 85),
                "Mythic": (86, 92), "Secret": (86, 94)}
RARITY_COLOURS = {"Common": (205, 205, 210), "Rare": (70, 165, 255), "Epic": (175, 100, 255),
                  "Legendary": (232, 182, 72), "Mythic": (255, 60, 120), "Secret": (120, 255, 220)}

HOUSES: dict[str, dict] = {
    "Frost": {"glyph": "❄", "colour": (120, 200, 255), "motto": "Cool heads, perfect aim",
              "beats": "Evergreen", "verb": "freezes", "shape": (1.00, 1.05, 1.05),
              "style": "Balanced and quick. Freezes and shields."},
    "Ember": {"glyph": "🔥", "colour": (255, 110, 60), "motto": "Hot cocoa, hotter pace",
              "beats": "Frost", "verb": "melts", "shape": (0.85, 1.25, 1.05),
              "style": "Hits hardest, breaks easiest."},
    "Tinsel": {"glyph": "✨", "colour": (255, 205, 80), "motto": "All sparkle, all heart",
               "beats": "Ember", "verb": "outshines", "shape": (0.95, 0.95, 1.15),
               "style": "Fastest. Heals, revives and weakens."},
    "Evergreen": {"glyph": "🌲", "colour": (90, 200, 120), "motto": "Steady all season",
                  "beats": "Tinsel", "verb": "outlasts", "shape": (1.30, 0.90, 0.70),
                  "style": "Most Cheer. Slow, but very hard to snow under."},
}
SUPER_EFFECTIVE = 1.5
CRIT_CHANCE, CRIT_MULT = 0.10, 1.5

VARIANTS = {  # name: (label, binder multiplier, melt multiplier)
    "normal": ("Normal", 1.0, 1), "holo": ("Holo", 1.5, 2), "gold": ("Gold Foil", 2.5, 4),
    "prism": ("Prism", 4.0, 8), "alt_art": ("Alt Art", 5.0, 10),
}
GRADE_NAMES = {10: "Gem Mint", 9: "Mint", 8: "Near Mint", 7: "Excellent", 6: "Very Good", 5: "Good",
               4: "Played", 3: "Worn", 2: "Damaged", 1: "Chewed by a reindeer"}
GRADE_WEIGHTS = {10: 6, 9: 20, 8: 30, 7: 20, 6: 11, 5: 6, 4: 3.4, 3: 1.8, 2: 1.2, 1: 0.6}

LEVEL_XP = [0, 50, 120, 220, 350]  # XP needed for levels 1..5
XP_WIN, XP_LOSS, XP_MERGE = 25, 10, 60

RARITY_POINTS = {"Common": 10, "Rare": 25, "Epic": 60, "Legendary": 150, "Mythic": 400, "Secret": 600}
MELT = {"Common": 5, "Rare": 15, "Epic": 40, "Legendary": 100, "Mythic": 250, "Secret": 300}
SNOW_PER_TICKET = 100
WELCOME_TICKETS = 3
WIN_TICKETS_PER_DAY = 3
PITY_PACKS = 10  # a Legendary or better is guaranteed at least once every 10 packs
HOUSE_BONUS, SET_BONUS = 500, 2500
RANKS = [(0, "Snowflake"), (300, "Elf in Training"), (1000, "Sleigh Pilot"), (2500, "Head Elf"),
         (6000, "Legend Keeper"), (12000, "North Pole Legend")]


def beats(a: str, b: str) -> bool:
    return HOUSES.get(a, {}).get("beats") == b


def level_for(xp: int) -> int:
    return max(i + 1 for i, need in enumerate(LEVEL_XP) if xp >= need)


def stats_for(rating: int, house: str, tweak: int = 0) -> dict[str, int]:
    hc, ht, hd = HOUSES[house]["shape"]
    rnd = random.Random(tweak)
    j = lambda: rnd.uniform(0.96, 1.04)  # noqa: E731 - small per-card personality
    return {"cheer": min(99, round(rating * 0.8 * hc * j())), "throw": round(rating * 0.38 * ht * j()),
            "dash": min(99, round(rating * 0.85 * hd * j()))}


class CardRecord(BaseModel):
    """One physical card. Embedded in the card PNG, so the PNG is the trade file."""
    card_id: str
    legend_id: str = "custom"  # set legend id, boss id ("boss-krampus") or "custom"
    no: int = 0  # set number; 0 for custom cards
    name: str = Field(max_length=40)
    species: str = Field(default="", max_length=60)
    house: str
    rarity: str
    base_rating: int = Field(ge=30, le=99)
    variant: str = "normal"
    grade: int = Field(default=8, ge=1, le=10)
    xp: int = Field(default=0, ge=0)
    ability: str = "blizzard"
    flavour: str = Field(default="", max_length=300)
    title: str = Field(default="", max_length=80)  # custom cards: e.g. "The Spreadsheet Whisperer"
    department: str = Field(default="", max_length=60)
    art: str = ""  # "legend:<id>", "boss:<id>", "alt:<card_id>" or "custom:<card_id>"
    series: str = "S2"
    minted_at: str = ""
    minted_by: str = ""
    owners: list[str] = Field(default_factory=list)
    lucky: bool = False  # custom cards: the quiz rolled a god roll
    seal: str = ""

    @property
    def level(self) -> int:
        return level_for(self.xp)

    @property
    def rating(self) -> int:
        return min(99, self.base_rating + 2 * (self.level - 1))

    @property
    def stats(self) -> dict[str, int]:
        return stats_for(self.rating, self.house, _tweak(self.legend_id if self.legend_id != "custom" else self.card_id))

    @property
    def is_set_card(self) -> bool:
        return self.legend_id in LEGENDS

    def number_label(self) -> str:
        if self.legend_id.startswith("boss-"):
            return f"#{self.no:02d}/{SET_SIZE} SECRET"
        return f"#{self.no:02d}/{SET_SIZE}" if self.no else "CUSTOM"

    def sealed_body(self) -> dict:
        return self.model_dump(exclude={"seal", "owners", "xp", "grade", "variant"}) | {
            "variant": self.variant}

    def view(self) -> dict:
        """Everything the UI needs, derived values included."""
        ab = ABILITIES.get(self.ability, {})
        nxt = LEVEL_XP[self.level] if self.level < len(LEVEL_XP) else None
        return {**self.model_dump(), "level": self.level, "rating": self.rating, "stats": self.stats,
                "ability_name": ab.get("name", ""), "ability_text": ab.get("text", ""),
                "variant_label": VARIANTS[self.variant][0], "grade_name": GRADE_NAMES[self.grade],
                "number": self.number_label(), "next_level_xp": nxt, "score": card_score(self),
                "melt": melt_value(self)}


def _tweak(key: str) -> int:
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)


def seal_for(card: CardRecord) -> str:
    """A tamper seal (not security: the code is open). Catches casual edits to a card file.
    Grade, XP and owners can change legitimately (polish, battles, trades), so they're excluded;
    validate_card bounds them instead."""
    blob = json.dumps(card.sealed_body(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(("north-pole-mint/2/" + blob).encode()).hexdigest()[:16]


def validate_card(card: CardRecord) -> str | None:
    if card.rarity not in RATING_RANGE or card.house not in HOUSES or card.variant not in VARIANTS:
        return "it isn't from any known set"
    lo, hi = RATING_RANGE[card.rarity]
    if card.is_set_card:
        leg = LEGENDS[card.legend_id]
        if (card.rarity, card.base_rating, card.house) != (leg["rarity"], leg["rating"], leg["house"]):
            return "its printed stats don't match the set list"
    elif not (lo <= card.base_rating <= hi + (10 if card.lucky else 0)):
        return f"its rating is off the chart for a {card.rarity}"
    if card.ability not in ABILITIES:
        return "it has an ability nobody has heard of"
    if card.xp > LEVEL_XP[-1] + 2000:
        return "it has more experience than Santa"
    if card.seal != seal_for(card):
        return "its mint seal is broken (the card file was edited)"
    return None


def card_score(card: CardRecord) -> int:
    return round(RARITY_POINTS[card.rarity] * VARIANTS[card.variant][1] * (card.grade / 8)
                 + 5 * (card.level - 1))


def melt_value(card: CardRecord) -> int:
    return MELT[card.rarity] * VARIANTS[card.variant][2]


def polish_cost(card: CardRecord) -> int | None:
    """Snowflakes to raise the grade by one. Gem Mint 10 can only come out of a pack."""
    return None if card.grade >= 9 else 15 * (card.grade + 1)


def rank_for(score: int) -> str:
    return [name for need, name in RANKS if score >= need][-1]


# ---------------------------------------------------------------- packs

PACK_SLOTS = [  # weights per slot: five cards, revealed one at a time
    {"Common": 75, "Rare": 25},
    {"Common": 75, "Rare": 25},
    {"Common": 70, "Rare": 30},
    {"Rare": 70, "Epic": 25, "Legendary": 5},
    {"Rare": 44, "Epic": 35, "Legendary": 16, "Mythic": 3.5, "Secret": 1.5},  # the hit slot
]
VARIANT_WEIGHTS = {"normal": 80, "holo": 13, "gold": 5, "prism": 2}
ALT_ART_CHANCE = 0.35  # Legendary and up: a one-of-a-kind Alt Art (paints 1 new image)


def roll_grade(rnd: random.Random) -> int:
    return rnd.choices(list(GRADE_WEIGHTS), weights=list(GRADE_WEIGHTS.values()))[0]


def roll_pack(rnd: random.Random, packs_since_hit: int, bosses: list[str]) -> list[dict]:
    """Five slots: rarity, legend, variant, grade. Pity forces the hit slot to Legendary+."""
    slots = []
    for i, weights in enumerate(PACK_SLOTS):
        if i == len(PACK_SLOTS) - 1 and packs_since_hit + 1 >= PITY_PACKS:
            weights = {"Legendary": 80, "Mythic": 14, "Secret": 6}
        rarity = rnd.choices(list(weights), weights=list(weights.values()))[0]
        if rarity == "Secret":
            legend_id = f"boss-{rnd.choice(bosses)}"
        else:
            pool = [k for k, v in LEGENDS.items() if v["rarity"] == rarity]
            legend_id = rnd.choice(pool)
        variant = rnd.choices(list(VARIANT_WEIGHTS), weights=list(VARIANT_WEIGHTS.values()))[0]
        if rarity in ("Legendary", "Mythic", "Secret") and rnd.random() < ALT_ART_CHANCE:
            variant = "alt_art"
        slots.append({"slot": i, "rarity": rarity, "legend_id": legend_id, "variant": variant,
                      "grade": roll_grade(rnd)})
    # Reveal order: the best card last, like a real pack.
    slots.sort(key=lambda s: (RARITIES.index(s["rarity"]), list(VARIANTS).index(s["variant"])))
    for i, s in enumerate(slots):
        s["slot"] = i
    return slots


# ---------------------------------------------------------------- the quiz (custom cards)

QUIZ = [
    {"key": "q_snow_day", "question": "A snow day! You...",
     "options": {"build a perfect snow fort": "Evergreen", "start a snowball war": "Ember",
                 "make snow angels with everyone": "Tinsel", "ski the steepest run": "Frost"}},
    {"key": "q_drink", "question": "Your holiday drink?",
     "options": {"chili hot chocolate": "Ember", "peppermint iced latte": "Frost",
                 "sparkling cider": "Tinsel", "pine needle tea": "Evergreen"}},
    {"key": "q_role", "question": "In a team, you're the one who...",
     "options": {"keeps everyone calm": "Evergreen", "closes the deal": "Ember",
                 "lifts the mood": "Tinsel", "spots the mistake": "Frost"}},
    {"key": "q_move", "question": "Pick a signature move",
     "options": {"one huge snowball": "blizzard", "strike first, ask later": "pounce",
                 "a cocoa break for the team": "hot_cocoa", "the perfect block": "gift_wrap",
                 "a pep talk": "rally", "freeze them mid-throw": "freeze"}},
    {"key": "q_spirit", "question": "Your spirit animal",
     "options": {"reindeer": "a reindeer", "snow owl": "a snowy owl", "polar bear": "a polar bear",
                 "black cat": "a sleek black cat", "penguin": "a penguin", "fox": "an arctic fox"}},
]
CUSTOM_RARITY = {"Common": 38, "Rare": 32, "Epic": 18, "Legendary": 9, "Mythic": 3}
LUCKY_CHANCE = 0.04  # the god roll: +10 Rating on top, can beat Mythics


def quiz_result(answers: dict[str, str], rnd: random.Random) -> dict:
    """House from the majority of house answers, ability from the move, rarity and rating by RNG."""
    votes: dict[str, int] = {}
    for q in QUIZ[:3]:
        h = q["options"].get(answers.get(q["key"], ""))
        if h is None:
            h = rnd.choice(list(q["options"].values()))
        votes[h] = votes.get(h, 0) + 1
    house = max(sorted(votes), key=lambda h: votes[h])
    ability = QUIZ[3]["options"].get(answers.get("q_move", "")) or rnd.choice(list(QUIZ[3]["options"].values()))
    spirit = QUIZ[4]["options"].get(answers.get("q_spirit", "")) or rnd.choice(list(QUIZ[4]["options"].values()))
    rarity = rnd.choices(list(CUSTOM_RARITY), weights=list(CUSTOM_RARITY.values()))[0]
    lo, hi = RATING_RANGE[rarity]
    rating = rnd.randint(lo, hi)
    lucky = rnd.random() < LUCKY_CHANCE
    if lucky:
        rating = min(99, rating + 10)
    return {"house": house, "ability": ability, "spirit": spirit, "rarity": rarity,
            "rating": rating, "lucky": lucky}


# ---------------------------------------------------------------- Snowball Showdown (3 v 3)

GIFTS = {
    "cocoa_party": ("Hot Cocoa Party", "Heal your whole team to full Cheer."),
    "second_wind": ("Second Wind", "Revive every snowed-under card at 50% Cheer."),
    "mittens": ("Mittens of Might", "+6 Throw for your whole team for the rest of the run."),
    "turbo_boots": ("Turbo Boots", "+12 Dash for your whole team for the rest of the run."),
    "lucky_scarf": ("Lucky Scarf", "Critical snowballs on 1 in 4 throws for the rest of the run."),
    "double_up": ("Double Up", "Every card can use its ability twice per fight."),
}


def fighter(card: CardRecord) -> dict:
    s = card.stats
    return {"card_id": card.card_id, "legend_id": card.legend_id, "name": card.name, "house": card.house, "rarity": card.rarity,
            "rating": card.rating, "level": card.level, "max": s["cheer"], "cheer": s["cheer"],
            "throw": s["throw"], "dash": s["dash"], "ability": card.ability, "uses": 0,
            "throw_mod": 0, "ko": False, "boss": card.legend_id.startswith("boss-")}


def side(cards: list[CardRecord]) -> dict:
    return {"team": [fighter(c) for c in cards], "active": 0, "boost": 0, "dash_boost": 0,
            "skip": False, "crit": CRIT_CHANCE, "ability_uses": 1}


def active(s: dict) -> dict:
    return s["team"][s["active"]]


def alive(s: dict) -> list[int]:
    return [i for i, f in enumerate(s["team"]) if not f["ko"]]


def can_use_ability(s: dict) -> bool:
    return active(s)["uses"] < s["ability_uses"]


def legal_moves(s: dict) -> list[dict]:
    moves = [{"kind": "throw"}]
    if can_use_ability(s):
        moves.append({"kind": "ability"})
    moves += [{"kind": "switch", "to": i} for i in alive(s) if i != s["active"]]
    return moves


def damage_preview(att_side: dict, def_side: dict) -> dict:
    a, d = active(att_side), active(def_side)
    eff = beats(a["house"], d["house"])
    base = max(1, a["throw"] + att_side["boost"] + a["throw_mod"])
    return {"damage": round(base * (SUPER_EFFECTIVE if eff else 1)), "super": eff,
            "resisted": beats(d["house"], a["house"])}


def _hit(state, who, mult, rnd, log, extra=0) -> None:
    me, foe = state[who], state[_other(who)]
    a, d = active(me), active(foe)
    if foe.get("shield"):
        log.append({"who": who, "kind": "blocked", "text": f"{d['name']}'s Gift Wrap blocks the snowball!"})
        return
    eff = beats(a["house"], d["house"])
    crit = rnd.random() < me["crit"]
    base = max(1, a["throw"] + me["boost"] + a["throw_mod"]) * mult + extra
    dmg = max(1, round(base * (SUPER_EFFECTIVE if eff else 1) * (CRIT_MULT if crit else 1)))
    d["cheer"] = max(0, d["cheer"] - dmg)
    log.append({"who": who, "kind": "hit", "damage": dmg, "super": eff, "crit": crit,
                "target": d["name"],
                "text": f"{a['name']} hits {d['name']} for {dmg}"
                        + (" (super effective!)" if eff else "") + (" Critical!" if crit else "")})
    if d["cheer"] == 0:
        d["ko"] = True
        log.append({"who": _other(who), "kind": "ko", "text": f"{d['name']} is snowed under!"})
        nxt = alive(foe)
        if nxt:
            foe["active"] = nxt[0]
            log.append({"who": _other(who), "kind": "send", "text": f"{active(foe)['name']} steps up."})


def _other(who: str) -> str:
    return "rival" if who == "you" else "you"


def _ability(state, who, rnd, log) -> None:
    me, foe = state[who], state[_other(who)]
    a = active(me)
    a["uses"] += 1
    ab = a["ability"]
    log.append({"who": who, "kind": "ability", "text": f"{a['name']} uses {ABILITIES[ab]['name']}!"})
    if ab == "blizzard":
        _hit(state, who, 1.6, rnd, log)
    elif ab == "pounce":
        _hit(state, who, 1.4, rnd, log)
    elif ab == "freeze":
        _hit(state, who, 0.6, rnd, log)
        foe["skip"] = True
    elif ab == "hot_cocoa":
        heal = round(a["max"] * 0.4)
        a["cheer"] = min(a["max"], a["cheer"] + heal)
        log.append({"who": who, "kind": "heal", "text": f"{a['name']} drinks cocoa: +{heal} Cheer."})
    elif ab == "gift_wrap":
        me["shield"] = True
    elif ab == "rally":
        me["boost"] += 6
        log.append({"who": who, "kind": "buff", "text": "The whole team gets +6 Throw!"})
    elif ab == "tinsel_trap":
        _hit(state, who, 0.5, rnd, log)
        if not active(foe)["ko"]:
            active(foe)["throw_mod"] -= 8
            log.append({"who": who, "kind": "debuff", "text": f"{active(foe)['name']} is tangled: -8 Throw."})
    elif ab == "avalanche":
        down = sum(f["ko"] for f in me["team"])
        _hit(state, who, 1.0, rnd, log, extra=15 * down)
    elif ab == "snow_angel":
        down = [f for f in me["team"] if f["ko"]]
        if down:
            f = down[0]
            f["ko"], f["cheer"] = False, round(f["max"] * 0.4)
            log.append({"who": who, "kind": "heal", "text": f"{f['name']} is back up with {f['cheer']} Cheer!"})
        else:
            heal = round(a["max"] * 0.25)
            a["cheer"] = min(a["max"], a["cheer"] + heal)
            log.append({"who": who, "kind": "heal", "text": f"{a['name']} glows: +{heal} Cheer."})
    elif ab == "sleigh_dash":
        _hit(state, who, 1.0, rnd, log)
        bench = [i for i in alive(me) if i != me["active"]]
        if bench and not active(me)["ko"]:
            me["active"] = max(bench, key=lambda i: me["team"][i]["cheer"])
            log.append({"who": who, "kind": "send", "text": f"{active(me)['name']} dashes in!"})


def _speed(state, who, move) -> tuple:
    a = active(state[who])
    first = move["kind"] == "ability" and a["ability"] in ("gift_wrap", "pounce")
    return (first, a["dash"] + state[who]["dash_boost"], who == "you")


def resolve_turn(state: dict, you_move: dict, rival_move: dict, seed: str) -> list[dict]:
    """Apply one turn in place. Switches go first, then the faster card throws first."""
    rnd = random.Random(f"{seed}/{state['fight']}/{state['turn']}")
    log: list[dict] = []
    moves = {"you": you_move, "rival": rival_move}
    for who in ("you", "rival"):
        state[who]["shield"] = False
    for who in ("you", "rival"):
        m = moves[who]
        if m["kind"] == "switch" and m.get("to") in alive(state[who]) and m["to"] != state[who]["active"]:
            state[who]["active"] = m["to"]
            log.append({"who": who, "kind": "send", "text": f"{active(state[who])['name']} switches in."})
    order = sorted(["you", "rival"], key=lambda w: _speed(state, w, moves[w]), reverse=True)
    start = {w: state[w]["active"] for w in ("you", "rival")}
    for who in order:
        m = moves[who]
        if m["kind"] == "switch" or not alive(state["you"]) or not alive(state["rival"]):
            continue
        if state[who]["active"] != start[who]:
            continue  # its card was snowed under this turn; the replacement waits a turn
        actor = active(state[who])
        if state[who]["skip"]:
            state[who]["skip"] = False
            log.append({"who": who, "kind": "frozen", "text": f"{actor['name']} is frozen solid and can't throw!"})
            continue
        if m["kind"] == "ability" and can_use_ability(state[who]):
            _ability(state, who, rnd, log)
        else:
            _hit(state, who, 1.0, rnd, log)
    state["turn"] += 1
    return log


def fight_winner(state: dict) -> str | None:
    if not alive(state["rival"]):
        return "you"
    if not alive(state["you"]):
        return "rival"
    return None


def rival_fallback(state: dict) -> dict:
    """A sensible rival when the AI coach is unavailable."""
    me, foe = state["rival"], state["you"]
    a = active(me)
    if can_use_ability(me):
        ab = a["ability"]
        if ab in ("hot_cocoa", "snow_angel") and a["cheer"] < a["max"] * 0.5:
            return {"kind": "ability"}
        if ab in ("blizzard", "pounce", "avalanche", "freeze") and active(foe)["cheer"] <= damage_preview(me, foe)["damage"] * 1.6:
            return {"kind": "ability"}
    if beats(active(foe)["house"], a["house"]):
        better = [i for i in alive(me) if i != me["active"] and not beats(active(foe)["house"], me["team"][i]["house"])]
        if better and a["cheer"] > a["max"] * 0.3:
            return {"kind": "switch", "to": better[0]}
    return {"kind": "throw"}


def parse_move(reply, state: dict) -> dict | None:
    """'throw', 'ability', 'switch 2' / a bench card's name, or {'kind': ...}."""
    s = state["you"]
    if isinstance(reply, dict):
        if set(reply) == {"result"}:
            reply = reply["result"]
        else:
            kind = str(reply.get("kind", "")).lower()
            if kind == "switch":
                to = reply.get("to")
                return {"kind": "switch", "to": int(to)} if isinstance(to, int) and to in alive(s) and to != s["active"] else None
            return {"kind": kind} if kind in ("throw", "ability") else None
    text = str(reply or "").strip().lower()
    if text in ("forfeit", "quit", "cancel"):
        return {"kind": "forfeit"}
    if text in ("t", "throw", "snowball", "attack", "hit", ""):
        return {"kind": "throw"}
    if text in ("a", "ability", "special") or text == ABILITIES[active(s)["ability"]]["name"].lower():
        return {"kind": "ability"} if can_use_ability(s) else {"kind": "throw"}
    if text.startswith("switch") or text.startswith("swap"):
        rest = text.split(maxsplit=1)[1] if " " in text else ""
        for i in alive(s):
            if i == s["active"]:
                continue
            if rest in (str(i + 1), s["team"][i]["name"].lower()) or not rest:
                return {"kind": "switch", "to": i}
        return None
    for i in alive(s):
        if i != s["active"] and s["team"][i]["name"].lower() == text:
            return {"kind": "switch", "to": i}
    return None


def apply_gift(state: dict, gift: str) -> str:
    s = state["you"]
    if gift == "cocoa_party":
        for f in s["team"]:
            if not f["ko"]:
                f["cheer"] = f["max"]
    elif gift == "second_wind":
        for f in s["team"]:
            if f["ko"]:
                f["ko"], f["cheer"] = False, round(f["max"] * 0.5)
    elif gift == "mittens":
        s["perm_boost"] = s.get("perm_boost", 0) + 6
    elif gift == "turbo_boots":
        s["dash_boost"] += 12
    elif gift == "lucky_scarf":
        s["crit"] = 0.25
    elif gift == "double_up":
        s["ability_uses"] = 2
    return GIFTS[gift][0]


def next_fight(state: dict, rival_cards: list[CardRecord]) -> None:
    """Between gauntlet fights: heal half the missing Cheer, reset abilities, meet the next boss."""
    s = state["you"]
    for f in s["team"]:
        f["uses"], f["throw_mod"] = 0, 0
        if not f["ko"]:
            f["cheer"] += (f["max"] - f["cheer"]) // 2
    s["boost"] = s.get("perm_boost", 0)
    s["skip"] = False
    s["active"] = alive(s)[0] if alive(s) else 0
    state["rival"] = side(rival_cards)
    state["fight"] += 1
    state["turn"] = 1
