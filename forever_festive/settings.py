"""Runtime configuration. Everything cost-relevant comes from the environment.

Model policy (from the project owner): use the Nano Banana *lite* image model for
testing. Steps that need reference images or editing (Sneaker Lab, Multiverse) use
Nano Banana 2.1, approved by Kelby on 2026-12-02 because it costs the same as Lite.
Nano Banana 2 stays available as a fallback. See docs/budget-and-models.md.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

# Model IDs as listed on Google's models + pricing pages (checked 2026-12-02).
NANO_BANANA_2_LITE = "gemini-3.1-flash-lite-image"  # default: text-to-image, 1K only
NANO_BANANA_2_1 = "gemini-nano-banana-2.1"  # reference images + editing, same 1K price as Lite
NANO_BANANA_2 = "gemini-3.1-flash-image"  # fallback only, 2x the 1K price of 2.1
FLASH_LITE_TEXT = "gemini-3.1-flash-lite"

# Public Developer API Standard-tier output-image prices, USD per 1K image (2026-12-02).
# Not a PUMA contract rate. Input tokens are billed separately.
IMAGE_PRICE_USD = {
    NANO_BANANA_2_LITE: 0.0336,
    NANO_BANANA_2_1: 0.0336,
    NANO_BANANA_2: 0.067,
}

# Kelby's choice (2026-12-02, budget thread option "2.1 plus Lite, 8 credits"):
# product-reference challenges use 2.1; the rest use Lite. Override per challenge with
# FESTIVE_IMAGE_MODEL_<CHALLENGE_ID upper> (e.g. FESTIVE_IMAGE_MODEL_SNEAKER_LAB).
# Brand refresh (2026-12-02): a side-by-side of 2 vs 2.1 on the new prompts showed 2.1 matching
# 2 in quality, following "plain, unbranded" better, at Lite's price. So every challenge
# now defaults to 2.1 (docs/art-direction.md, docs/gallery/v2/nb2-vs-nb21.jpg).
DEFAULT_IMAGE_MODEL_BY_CHALLENGE = {
    "sneaker_lab": NANO_BANANA_2_1,
    "multiverse": NANO_BANANA_2_1,
    "holiday_legends": NANO_BANANA_2_1,
    "ugly_sweater": NANO_BANANA_2_1,
    "snow_globe": NANO_BANANA_2_1,
    "holiday_comic": NANO_BANANA_2_1,  # lettering: 2.1 spells the bubbles well
    "action_figure": NANO_BANANA_2_1,
    "card_pack": NANO_BANANA_2_1,
    "snowball_showdown": NANO_BANANA_2_1,
    "photo_booth": NANO_BANANA_2_1,
    "nice_list": NANO_BANANA_2_1,  # gift / coal picture with the catalog shoe as reference  # editing + multi-image input: 2.1, never Lite
}


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    text_model: str = field(default_factory=lambda: _env("FESTIVE_TEXT_MODEL", FLASH_LITE_TEXT))
    # Fallback for anything not in DEFAULT_IMAGE_MODEL_BY_CHALLENGE.
    image_model: str = field(default_factory=lambda: _env("FESTIVE_IMAGE_MODEL", NANO_BANANA_2_LITE))
    image_size: str = field(default_factory=lambda: _env("FESTIVE_IMAGE_SIZE", "1K"))
    max_llm_calls_per_invocation: int = field(
        default_factory=lambda: int(_env("FESTIVE_MAX_LLM_CALLS", "10"))
    )
    # 5 planned images across challenges 01-04 + 3 retries (docs/budget-and-models.md).
    image_credits_per_employee: int = field(
        default_factory=lambda: int(os.environ.get("FESTIVE_MAX_IMAGES")
                                    or _env("FESTIVE_IMAGE_CREDITS", "40"))
    )
    text_attempts_per_employee: int = field(
        default_factory=lambda: int(_env("FESTIVE_TEXT_ATTEMPTS", "25"))
    )
    # Per-process spend cap for local use (image list price). FESTIVE_EVENT_BUDGET_USD is the old name.
    event_budget_usd: float = field(
        default_factory=lambda: float(
            os.environ.get("FESTIVE_BUDGET_USD") or _env("FESTIVE_EVENT_BUDGET_USD", "1.0"))
    )
    kill_switch: bool = field(default_factory=lambda: _env("FESTIVE_KILL_SWITCH", "0") == "1")

    def image_model_for(self, challenge_id: str) -> str:
        override = os.environ.get(f"FESTIVE_IMAGE_MODEL_{challenge_id.upper()}")
        if override:
            return override
        if os.environ.get("FESTIVE_TEST_ALL_LITE") == "1":  # cheap end-to-end testing
            return NANO_BANANA_2_LITE
        return DEFAULT_IMAGE_MODEL_BY_CHALLENGE.get(challenge_id, self.image_model)


def get_settings() -> Settings:
    return Settings()
