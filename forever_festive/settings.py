"""Runtime configuration. Everything cost-relevant comes from the environment.

Model policy (from the project owner): use the Nano Banana *lite* image model for
testing, and Nano Banana 2 only when a challenge genuinely needs it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

# Model IDs as listed on ai.google.dev (models + image-generation pages, 2026-12-02).
NANO_BANANA_2_LITE = "gemini-3.1-flash-lite-image"  # testing default, 1K only
NANO_BANANA_2 = "gemini-3.1-flash-image"  # escalation only
FLASH_LITE_TEXT = "gemini-3.1-flash-lite"

# Public Developer API output-image prices (USD per 1K image, docs/04). Not a PUMA contract rate.
IMAGE_PRICE_USD = {
    NANO_BANANA_2_LITE: 0.034,
    NANO_BANANA_2: 0.067,
}


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    text_model: str = field(default_factory=lambda: _env("FESTIVE_TEXT_MODEL", FLASH_LITE_TEXT))
    image_model: str = field(default_factory=lambda: _env("FESTIVE_IMAGE_MODEL", NANO_BANANA_2_LITE))
    # Opt-in escalation model; only used where a challenge config asks for it.
    image_model_escalation: str = field(
        default_factory=lambda: _env("FESTIVE_IMAGE_MODEL_ESCALATION", NANO_BANANA_2)
    )
    image_size: str = field(default_factory=lambda: _env("FESTIVE_IMAGE_SIZE", "1K"))
    max_llm_calls_per_invocation: int = field(
        default_factory=lambda: int(_env("FESTIVE_MAX_LLM_CALLS", "10"))
    )
    image_credits_per_employee: int = field(
        default_factory=lambda: int(_env("FESTIVE_IMAGE_CREDITS", "10"))
    )
    text_attempts_per_employee: int = field(
        default_factory=lambda: int(_env("FESTIVE_TEXT_ATTEMPTS", "25"))
    )
    # ASSUMPTION: the event budget cap is Kelby's decision (docs/06). 0 means "no paid calls".
    event_budget_usd: float = field(
        default_factory=lambda: float(_env("FESTIVE_EVENT_BUDGET_USD", "0"))
    )
    kill_switch: bool = field(default_factory=lambda: _env("FESTIVE_KILL_SWITCH", "0") == "1")


def get_settings() -> Settings:
    return Settings()
