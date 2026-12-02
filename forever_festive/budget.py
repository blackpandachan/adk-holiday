"""Image-credit budget calculator for challenges 01-04 (stdlib only, no model calls).

    python -m forever_festive.budget --employees 1000 --participation 60

Prices are public Gemini Developer API Standard-tier output-image rates (checked
2026-12-02), not PUMA contract rates. Input/text tokens, hosting and storage are
excluded; the contingency is an assumption, not a measurement.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .settings import IMAGE_PRICE_USD, NANO_BANANA_2, NANO_BANANA_2_1, NANO_BANANA_2_LITE


@dataclass(frozen=True)
class ChallengePlan:
    name: str
    planned_images: int  # most paid images one run may use without a retry
    model: str


# Planned images per run, from workflows/01-04 in the planning kit.
CHALLENGES = (
    ChallengePlan("sneaker_lab", 2, NANO_BANANA_2_1),  # generate + one review-driven revision
    ChallengePlan("holiday_legends", 1, NANO_BANANA_2_LITE),
    ChallengePlan("multiverse", 1, NANO_BANANA_2_1),  # edits a product reference image
    ChallengePlan("ugly_sweater", 1, NANO_BANANA_2_LITE),
)
RETRIES = 3  # free re-rolls per employee, usable on any challenge
RETRIES_PER_CHALLENGE = 1  # per-challenge cap = planned_images + this


def planned_images() -> int:
    return sum(c.planned_images for c in CHALLENGES)


def default_credits() -> int:
    return planned_images() + RETRIES


def per_challenge_cap(challenge: ChallengePlan) -> int:
    return challenge.planned_images + RETRIES_PER_CHALLENGE


def price(model: str) -> Decimal:
    return Decimal(str(IMAGE_PRICE_USD[model]))


def worst_unit_price() -> Decimal:
    """Retries can land on any challenge, so budget them at the dearest planned model."""
    return max(price(c.model) for c in CHALLENGES)


def per_participant_usd(credits: int, *, all_on: str | None = None) -> Decimal:
    """Cost if one participant uses every credit.

    With ``all_on`` every image is priced at that model; otherwise planned images use
    each challenge's model and retries use the dearest planned model.
    """
    if credits < 0:
        raise ValueError("credits must be >= 0")
    if all_on is not None:
        return credits * price(all_on)
    planned = sum(c.planned_images * price(c.model) for c in CHALLENGES)
    base = min(credits, planned_images())
    # If fewer credits than planned images, price them at the dearest model (conservative).
    if credits < planned_images():
        return credits * worst_unit_price()
    return planned + (credits - base) * worst_unit_price()


def estimate(employees: int, participation_pct: int, credits: int, contingency_pct: int,
             all_on: str | None = None) -> dict[str, Decimal]:
    if employees < 0 or not 0 <= participation_pct <= 100 or contingency_pct < 0:
        raise ValueError("invalid budget inputs")
    participants = Decimal(employees) * participation_pct / 100
    each = per_participant_usd(credits, all_on=all_on)
    output = participants * each
    q = Decimal("0.01")
    return {
        "participants": participants,
        "images": participants * credits,
        "per_participant_usd": each.quantize(Decimal("0.0001"), ROUND_HALF_UP),
        "output_usd": output.quantize(q, ROUND_HALF_UP),
        "planning_usd": (output * (1 + Decimal(contingency_pct) / 100)).quantize(q, ROUND_HALF_UP),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--employees", type=int, default=1000)
    p.add_argument("--participation", type=int, default=60, help="percent")
    p.add_argument("--credits", type=int, default=default_credits())
    p.add_argument("--contingency", type=int, default=20, help="percent")
    p.add_argument("--all-on", choices=[NANO_BANANA_2_LITE, NANO_BANANA_2_1, NANO_BANANA_2],
                   help="price every image at one model instead of the per-challenge plan")
    a = p.parse_args()
    r = estimate(a.employees, a.participation, a.credits, a.contingency, a.all_on)
    print(f"Credits per employee: {a.credits} ({planned_images()} planned + {a.credits - planned_images()} retries)")
    print(f"Max output-image cost per participant: ${r['per_participant_usd']}")
    print(f"Images if every credit is used: {r['images']:,.0f}")
    print(f"Output-image cost: ${r['output_usd']:,}")
    print(f"Planning allowance (+{a.contingency}%): ${r['planning_usd']:,}")
    print("Excludes input/text tokens, hosting, storage and contract pricing differences.")


if __name__ == "__main__":
    main()
