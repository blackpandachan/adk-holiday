"""Application services the graph nodes need, injected once per process.

ADK loads ``root_agent`` from a module, so nodes can't take constructor
arguments from the runner. Nodes call ``get_services()`` instead; tests and the
API call ``set_services(...)`` first.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .decisions import Decider, FakeDecider, default_decider
from .images import FakeImageProvider, GeminiImageProvider, ImageProvider
from .ledger import Ledger
from .review import FakeReviewer, GeminiReviewer, Reviewer
from .settings import Settings, get_settings


@dataclass
class Services:
    settings: Settings
    ledger: Ledger
    images: ImageProvider
    reviewer: Reviewer = field(default_factory=FakeReviewer)
    decider: Decider = field(default_factory=FakeDecider)  # Gemini Decisions API (decisions.py)
    # Images per employee per event; the wallet is created lazily on first reserve.
    default_image_limit: int = field(default=8)


_services: Services | None = None


def default_services() -> Services:
    """Local wiring.

    Real images whenever credentials are found (API key or Vertex ADC), unless
    FESTIVE_FAKE_IMAGES=1. Spend is capped per process by FESTIVE_BUDGET_USD
    (default $1, roughly 15-30 images at public prices); the ledger refuses past it.
    """
    from .auth import configure_auth

    status = configure_auth()
    settings = get_settings()
    ledger = Ledger(os.environ.get("FESTIVE_LEDGER_PATH", ":memory:"))
    live = status.ok and os.environ.get("FESTIVE_FAKE_IMAGES") != "1"
    if live:
        ledger.configure_event(settings.event_budget_usd, enabled=not settings.kill_switch)
        images: ImageProvider = GeminiImageProvider()
        reviewer: Reviewer = GeminiReviewer(model=settings.text_model)
    else:
        # Fake images are free; give the fake event a notional budget so flows run.
        ledger.configure_event(max(settings.event_budget_usd, 5.0), enabled=not settings.kill_switch)
        images = FakeImageProvider()
        reviewer = FakeReviewer()
    decider = default_decider(status.mode, settings.text_model, live)
    return Services(settings=settings, ledger=ledger, images=images, reviewer=reviewer, decider=decider,
                    default_image_limit=settings.image_credits_per_employee)


def get_services() -> Services:
    global _services
    if _services is None:
        _services = default_services()
    return _services


def set_services(services: Services | None) -> None:
    global _services
    _services = services
