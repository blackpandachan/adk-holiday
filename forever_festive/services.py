"""Application services the graph nodes need, injected once per process.

ADK loads ``root_agent`` from a module, so nodes can't take constructor
arguments from the runner. Nodes call ``get_services()`` instead; tests and the
API call ``set_services(...)`` first.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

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
    # Images per employee per event; the wallet is created lazily on first reserve.
    default_image_limit: int = field(default=10)


_services: Services | None = None


def default_services() -> Services:
    """Local/dev wiring.

    Paid calls happen only when BOTH a key is present AND ``FESTIVE_LIVE_IMAGES=1``
    AND the event budget is above zero. Otherwise the fake provider is used.
    """
    settings = get_settings()
    ledger = Ledger(os.environ.get("FESTIVE_LEDGER_PATH", ":memory:"))
    live = (
        os.environ.get("FESTIVE_LIVE_IMAGES") == "1"
        and bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        and settings.event_budget_usd > 0
    )
    if live:
        ledger.configure_event(settings.event_budget_usd, enabled=not settings.kill_switch)
        images: ImageProvider = GeminiImageProvider()
        reviewer: Reviewer = GeminiReviewer(model=settings.text_model)
    else:
        # Fake images are free; give the fake event a notional budget so flows run.
        ledger.configure_event(max(settings.event_budget_usd, 5.0), enabled=not settings.kill_switch)
        images = FakeImageProvider()
        reviewer = FakeReviewer()
    return Services(settings=settings, ledger=ledger, images=images, reviewer=reviewer,
                    default_image_limit=settings.image_credits_per_employee)


def get_services() -> Services:
    global _services
    if _services is None:
        _services = default_services()
    return _services


def set_services(services: Services | None) -> None:
    global _services
    _services = services
