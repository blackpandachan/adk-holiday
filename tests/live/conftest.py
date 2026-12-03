"""Live end-to-end suite: real Gemini calls, real images, the real web app and the real `adk web`.

Opt-in only (it costs money, roughly $1-1.50 for everything at public prices):

    uv run pytest -m live tests/live                  # everything (about 10-15 minutes)
    uv run pytest -m live tests/live/test_live_web.py # just the workshop web app
    uv run pytest -m live tests/live -k photo_booth   # one workflow on both surfaces

Needs credentials (GEMINI_API_KEY in .env, or Vertex ADC) and, for the web tests, Playwright
(`uv sync --group screenshots`; it falls back to /opt/pw-browsers/chromium or CHROMIUM_PATH).
FESTIVE_LIVE_DRY=1 checks the suite itself almost for free: real text models, placeholder images,
and the image-content checks skipped. A dry run proves nothing about the images.

Otherwise nothing is stubbed: no fake models, no fake images. Every image, card, GIF and trace lands in
out/live/<timestamp>/ so you can look at them afterwards, and report.json there lists what each
test made and what the images cost at list price.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INPUTS = ROOT / "docs" / "gallery" / "photos" / "inputs"  # AI-made stand-in phone photos
RUN_DIR = ROOT / "out" / "live" / time.strftime("%Y%m%d-%H%M%S")
DRY = os.environ.get("FESTIVE_LIVE_DRY") == "1"
REPORT: dict = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "web": {}, "adk_web": {}, "spend": {}}


def _have_credentials() -> bool:
    from holiday_workshop.auth import configure_auth

    return configure_auth().ok


@pytest.fixture(autouse=True)
def _local_outputs(monkeypatch):
    """Overrides tests/conftest.py: live tests use real images and keep their outputs."""
    if not DRY:
        monkeypatch.delenv("FESTIVE_FAKE_IMAGES", raising=False)
    monkeypatch.setenv("FESTIVE_OUTPUT_DIR", str(RUN_DIR / "web"))


@pytest.fixture(scope="session", autouse=True)
def live_env():
    if not _have_credentials():
        pytest.skip("live tests need GEMINI_API_KEY or Vertex ADC (see .env.example)")
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    # Room for the whole sweep in one process; the ledger still refuses past it.
    os.environ.setdefault("FESTIVE_BUDGET_USD", "3")
    os.environ.setdefault("FESTIVE_MAX_IMAGES", "80")
    if DRY:
        os.environ["FESTIVE_FAKE_IMAGES"] = "1"
    else:
        os.environ.pop("FESTIVE_FAKE_IMAGES", None)
    os.environ["FESTIVE_OUTPUT_DIR"] = str(RUN_DIR / "web")
    from holiday_workshop.services import set_services
    set_services(None)  # rebuilt on first use with real providers
    yield RUN_DIR
    (RUN_DIR / "report.json").write_text(json.dumps(REPORT, indent=1, default=str))


def record(surface: str, name: str, **data) -> None:
    REPORT[surface].setdefault(name, {}).update(data)


def catalog_product() -> str:
    """Any product id from the catalog (the catalog changes; tests should not pin one)."""
    from holiday_workshop.review import catalog

    return next(iter(catalog()))


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if not REPORT["spend"]:
        return
    tr = terminalreporter
    tr.section("live spend (images at public list price)")
    for surface, s in REPORT["spend"].items():
        tr.write_line(f"{surface}: {s}")
    tr.write_line(f"outputs and report: {RUN_DIR}")
