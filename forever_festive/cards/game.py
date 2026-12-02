"""Holiday Legends: the card game rules. Pure Python, no model calls, fully deterministic.

Houses
    Every archetype belongs to one of four houses. Houses beat each other in a cycle, and the
    house with the edge gets +HOUSE_EDGE in a Snowball Showdown round:
        Ember melts Frost, Frost freezes Evergreen, Evergreen outlasts Tinsel,
        Tinsel outshines Ember.
Rarity
    Rarity sets a card's stat budget (the sum of its four stats), so a Mythic is stronger than
    a Common but a lucky Common can still win a round.
Stats
    festive_spirit, sleigh_speed, gift_wrapping, snowball_aim. The model's stats keep their
    shape (what the character is good at) but are rescaled to the rarity budget.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Literal

from pydantic import BaseModel, Field

STATS = ["festive_spirit", "sleigh_speed", "gift_wrapping", "snowball_aim"]
STAT_LABELS = {"festive_spirit": "Festive spirit", "sleigh_speed": "Sleigh speed",
               "gift_wrapping": "Gift wrapping", "snowball_aim": "Snowball aim"}
STAT_ALIASES = {
    "festive": "festive_spirit", "spirit": "festive_spirit", "fs": "festive_spirit",
    "speed": "sleigh_speed", "sleigh": "sleigh_speed", "ss": "sleigh_speed",
    "wrapping": "gift_wrapping", "gift": "gift_wrapping", "gifts": "gift_wrapping", "gw": "gift_wrapping",
    "aim": "snowball_aim", "snowball": "snowball_aim", "snowball_accuracy": "snowball_aim", "sa": "snowball_aim",
}

House = Literal["Frost", "Ember", "Tinsel", "Evergreen"]
HOUSES: dict[str, dict] = {
    "Frost": {"glyph": "❄", "colour": (120, 200, 255), "motto": "Cool heads, perfect aim",
              "lean": ("snowball_aim", "gift_wrapping"), "beats": "Evergreen",
              "verb": "freezes"},
    "Ember": {"glyph": "🔥", "colour": (255, 110, 60), "motto": "Hot cocoa, hotter pace",
              "lean": ("sleigh_speed", "festive_spirit"), "beats": "Frost", "verb": "melts"},
    "Tinsel": {"glyph": "✨", "colour": (255, 205, 80), "motto": "All sparkle, all heart",
               "lean": ("festive_spirit", "gift_wrapping"), "beats": "Ember", "verb": "outshines"},
    "Evergreen": {"glyph": "🌲", "colour": (90, 200, 120), "motto": "Steady all season",
                  "lean": ("sleigh_speed", "snowball_aim"), "beats": "Tinsel", "verb": "outlasts"},
}
ARCHETYPE_HOUSE = {
    "spreadsheet elf": "Frost", "ai architect": "Frost", "it help-desk hero": "Frost",
    "marketing menace": "Ember", "sales sleigh-driver": "Ember", "ice sprinter": "Ember",
    "design wizard": "Tinsel", "hr snow angel": "Tinsel", "retail reindeer": "Tinsel",
    "supply chain sorcerer": "Evergreen", "sleigh goalkeeper": "Evergreen",
    "snowboard wizard": "Evergreen",
}

RARITIES = ["Common", "Rare", "Epic", "Legendary", "Mythic"]
RARITY_WEIGHTS = {"Common": 40, "Rare": 30, "Epic": 17, "Legendary": 10, "Mythic": 3}
RARITY_BUDGET = {"Common": 200, "Rare": 220, "Epic": 240, "Legendary": 260, "Mythic": 280}
# Foil finish by rarity: drives the GIFs and how the binder shows the card.
FOIL = {"Common": "matte", "Rare": "holo", "Epic": "holo", "Legendary": "gold foil",
        "Mythic": "prism foil"}

HOUSE_EDGE = 8
SPECIAL_BOOST = 15
FLURRY_MAX = 12  # each round both cards add a 1..12 snow-flurry roll
ROUNDS = 3
SERIES = "Series 1: North Pole Office"


def house_for(archetype: str) -> str:
    key = archetype.strip().lower()
    if key in ARCHETYPE_HOUSE:
        return ARCHETYPE_HOUSE[key]
    n = int(hashlib.sha256(key.encode()).hexdigest(), 16)
    return list(HOUSES)[n % len(HOUSES)]


def beats(a: str, b: str) -> bool:
    return HOUSES.get(a, {}).get("beats") == b


def roll_rarity(rnd: random.Random, floor: str = "Common") -> str:
    allowed = RARITIES[RARITIES.index(floor):]
    return rnd.choices(allowed, weights=[RARITY_WEIGHTS[r] for r in allowed])[0]


def balance_stats(raw: dict[str, int] | None, rarity: str, house: str, seed: str) -> dict[str, int]:
    """Rescale stats to the rarity budget. The shape comes from the model (or the house lean)."""
    rnd = random.Random(seed)
    lean = HOUSES.get(house, HOUSES["Frost"])["lean"]
    weights = {}
    for s in STATS:
        base = float((raw or {}).get(s) or 0)
        if base <= 0:
            base = 60.0 * (1.3 if s == lean[0] else 1.15 if s == lean[1] else 0.85)
        weights[s] = base * rnd.uniform(0.9, 1.1)
    budget = RARITY_BUDGET.get(rarity, 220)
    total = sum(weights.values())
    out = {s: max(15, min(99, round(budget * w / total))) for s, w in weights.items()}
    # Nudge rounding/clamping drift back onto the budget, one point at a time.
    drift = budget - sum(out.values())
    order = sorted(STATS, key=lambda s: -weights[s])
    i = 0
    while drift and i < 400:
        s = order[i % 4]
        step = 1 if drift > 0 else -1
        if 15 <= out[s] + step <= 99:
            out[s] += step
            drift -= step
        i += 1
    return out


def normalise_stat(text: str) -> str | None:
    key = text.strip().lower().replace(" ", "_").replace("-", "_")
    if key in STATS:
        return key
    return STAT_ALIASES.get(key) or STAT_ALIASES.get(key.split("_")[0])


class CardRecord(BaseModel):
    """What a card file carries. Embedded in the card PNG so a card can be traded as one file."""
    card_id: str
    name: str = Field(max_length=40)
    title: str = Field(default="", max_length=120)
    archetype: str = Field(max_length=80)
    department: str = Field(default="", max_length=60)
    house: str
    rarity: str
    foil: str = "matte"
    stats: dict[str, int]
    special: str = Field(default="", max_length=120)
    catchphrase: str = Field(default="", max_length=120)
    origin: str = Field(default="", max_length=400)
    art_style: str = ""
    season: str = ""
    series: str = SERIES
    minted_at: str = ""
    minted_by: str = ""
    owners: list[str] = Field(default_factory=list)
    boss: bool = False
    seal: str = ""

    def power(self) -> int:
        return sum(self.stats.values())

    def body(self) -> dict:
        return self.model_dump(exclude={"seal", "owners"})


def seal_for(card: CardRecord) -> str:
    """A tamper seal (not security: the code is open). Catches casual edits to a card file."""
    blob = json.dumps(card.body(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(("north-pole-mint/" + blob).encode()).hexdigest()[:16]


def validate_card(card: CardRecord) -> str | None:
    """None when the card is legal; otherwise a friendly reason."""
    if card.rarity not in RARITY_BUDGET or card.house not in HOUSES:
        return "it isn't from any known set"
    if set(card.stats) != set(STATS) or not all(15 <= v <= 99 for v in card.stats.values()):
        return "its stats are off the scale"
    if card.power() > RARITY_BUDGET[card.rarity] + 2:
        return f"its stats are too strong for a {card.rarity}"
    if card.seal != seal_for(card):
        return "its mint seal is broken (the card file was edited)"
    return None


# ---------------------------------------------------------------- Snowball Showdown


class RoundResult(BaseModel):
    round: int
    caller: Literal["you", "rival"]
    stat: str
    you_base: int
    rival_base: int
    you_roll: int
    rival_roll: int
    you_edge: int
    rival_edge: int
    you_special: bool = False
    rival_special: bool = False
    you_total: int
    rival_total: int
    winner: Literal["you", "rival", "draw"]


def resolve_round(n: int, caller: str, stat: str, you: CardRecord, rival: CardRecord,
                  you_special: bool, rival_special: bool, seed: str) -> RoundResult:
    rnd = random.Random(f"{seed}/round/{n}")
    you_roll, rival_roll = rnd.randint(1, FLURRY_MAX), rnd.randint(1, FLURRY_MAX)
    you_edge = HOUSE_EDGE if beats(you.house, rival.house) else 0
    rival_edge = HOUSE_EDGE if beats(rival.house, you.house) else 0
    yt = you.stats[stat] + you_roll + you_edge + (SPECIAL_BOOST if you_special else 0)
    rt = rival.stats[stat] + rival_roll + rival_edge + (SPECIAL_BOOST if rival_special else 0)
    winner = "you" if yt > rt else "rival" if rt > yt else "draw"
    return RoundResult(round=n, caller=caller, stat=stat, you_base=you.stats[stat],
                       rival_base=rival.stats[stat], you_roll=you_roll, rival_roll=rival_roll,
                       you_edge=you_edge, rival_edge=rival_edge, you_special=you_special,
                       rival_special=rival_special, you_total=yt, rival_total=rt, winner=winner)


def caller_for(n: int) -> str:
    """You call rounds 1 and 3, the rival calls round 2."""
    return "rival" if n % 2 == 0 else "you"


def match_winner(rounds: list[RoundResult], you: CardRecord, rival: CardRecord) -> str:
    w = sum(r.winner == "you" for r in rounds)
    l = sum(r.winner == "rival" for r in rounds)
    if w != l:
        return "you" if w > l else "rival"
    margin = sum(r.you_total - r.rival_total for r in rounds)
    return "you" if margin > 0 else "rival" if margin < 0 else "draw"


def rival_fallback_pick(rival: CardRecord, special_left: bool) -> tuple[str, bool]:
    stat = max(STATS, key=lambda s: rival.stats[s])
    return stat, special_left
