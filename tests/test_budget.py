from decimal import Decimal

from forever_festive import budget
from forever_festive.settings import NANO_BANANA_2, Settings


def test_default_credits_cover_plan_plus_retries():
    assert budget.planned_images() == 5
    assert budget.default_credits() == 8
    assert Settings().image_credits_per_employee == budget.default_credits()


def test_per_challenge_cap():
    caps = {c.name: budget.per_challenge_cap(c) for c in budget.CHALLENGES}
    assert caps == {"sneaker_lab": 3, "holiday_legends": 2, "multiverse": 2, "ugly_sweater": 2}


def test_per_participant_cost():
    assert budget.per_participant_usd(8) == Decimal("0.2688")
    assert budget.per_participant_usd(8, all_on=NANO_BANANA_2) == Decimal("0.536")


def test_estimate_1000_at_60pct():
    r = budget.estimate(1000, 60, 8, 20)
    assert r["images"] == 4800
    assert r["output_usd"] == Decimal("161.28")
    assert r["planning_usd"] == Decimal("193.54")
