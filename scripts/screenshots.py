"""Capture screenshots of the workshop web app for docs/gallery.

    uv run python scripts/screenshots.py            # live: real models, about 8 images (~$0.30)
    uv run python scripts/screenshots.py --offline  # canned text + placeholder images, free

Starts the app on a free local port, drives it with Playwright (Chromium) through the
home page, the advent calendar, every workflow and the gallery, and writes PNGs to
docs/gallery/ui/ (or --out). Needs `uv sync --group screenshots` and
`uv run playwright install chromium` (or CHROMIUM_PATH pointing at a Chrome binary).
"""
from __future__ import annotations

import argparse
import itertools
import os
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# (file name, how to open it, workflow id) for each run captured. Doors come from the advent calendar.
RUNS = [
    ("snow-globe", "#day-6", "snow_globe"),
    ("sneaker-lab", "#day-1", "sneaker_lab"),
    ("trading-card", "#day-9", "holiday_legends"),
    ("multiverse", "#day-8", "multiverse"),
]


def offline_app():
    """The real app with a canned text model and placeholder images (no key needed)."""
    from forever_festive.web.server import create_app
    from tests.fakes import SchemaLlm, install_services
    from tests.test_holiday_legends import ANSWERS as LEGENDS

    n = itertools.count()
    brief = {"title": "Peppermint Drift", "description": "A festive concept.",
             "image_prompt": "a festive product photo", "color_palette": ["red", "white"],
             "visual_style": "studio", "aspect_ratio": "1:1"}
    llm = SchemaLlm(calls=[], answers={
        "CreativeBrief": brief,
        "Plaque": {"title": "Help Desk Winter Party", "rhyme": "The office is quiet\nThe snow is falling"},
        "DesignerConcept": lambda r: {"title": ["Reindeer Spreadsheet", "Blinking Yeti", "Tinsel Tornado"][next(n) % 3],
                                      "description": "Pom-poms, bells and a knitted pivot table."},
        "Judging": {"verdicts": [{"concept_id": c, "ugliness": u, "comment": "Magnificently wrong."}
                                 for c, u in zip("abc", (7, 9, 6))], "favourite": "b"},
        "CampaignCopy": {"tagline": "Even Santa needs an upgrade", "launch_copy": "Built for one long night.",
                         "drop_date": "December 24th"},
        **{k: v for k, v in LEGENDS.items() if k != "CreativeBrief"},
    })
    install_services()
    return create_app(model_for=lambda role: llm)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(app, port: int) -> uvicorn.Server:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server


def wait_done(page: Page, timeout_s: int) -> None:
    page.wait_for_selector("#result:not([hidden]), .ev.error", timeout=timeout_s * 1000)
    page.wait_for_function("() => !document.querySelector('#working')", timeout=timeout_s * 1000)
    page.wait_for_timeout(600)


def shoot(page: Page, out: Path, name: str, full: bool = True) -> None:
    path = out / f"{name}.png"
    page.screenshot(path=str(path), full_page=full)
    print(f"  {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="canned text and placeholder images")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "gallery" / "ui")
    ap.add_argument("--timeout", type=int, default=240, help="seconds to wait for each run")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    if args.offline:
        app = offline_app()
    else:
        from forever_festive.auth import configure_auth
        from forever_festive.web.server import create_app
        status = configure_auth()
        if not status.ok:
            sys.exit(f"No credentials ({status.detail}). Use --offline or set GEMINI_API_KEY.")
        app = create_app()
    port = free_port()
    server = serve(app, port)
    base = f"http://127.0.0.1:{port}/"

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception:  # noqa: BLE001 - browsers not downloaded: use a local Chrome/Chromium
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH")
                                         or "/opt/pw-browsers/chromium", args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=2,
                                reduced_motion="reduce")
        page.goto(base)
        page.wait_for_selector(".card")
        shoot(page, args.out, "01-workshop")
        page.click("text=24 Days of AI")
        shoot(page, args.out, "02-advent-calendar")

        for i, (name, door, _wf) in enumerate(RUNS, start=3):
            page.goto(base + door)
            page.reload()
            page.wait_for_selector("#make")
            page.click("#make")
            wait_done(page, args.timeout)
            page.evaluate("document.querySelector('#behind').open = true")
            shoot(page, args.out, f"{i:02d}-{name}")

        # Ugly sweater: the human-in-the-loop pick, then the result.
        page.goto(base + "#day-4")
        page.reload()
        page.click("#make")
        page.wait_for_selector("#ask:not([hidden]) .opt", timeout=args.timeout * 1000)
        page.wait_for_timeout(400)
        shoot(page, args.out, f"{len(RUNS) + 3:02d}-ugly-sweater-pick")
        page.click("#ask-options .opt:has(.score:has-text('⭐'))")
        wait_done(page, args.timeout)
        page.evaluate("document.querySelector('#behind').open = true")
        shoot(page, args.out, f"{len(RUNS) + 4:02d}-ugly-sweater-result")

        page.goto(base + "#gallery")
        page.reload()
        page.wait_for_selector(".gallery figure")
        page.wait_for_timeout(800)
        shoot(page, args.out, f"{len(RUNS) + 5:02d}-gallery")

        phone = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                 reduced_motion="reduce")
        phone.goto(base + "#advent")
        phone.wait_for_selector(".door")
        shoot(phone, args.out, f"{len(RUNS) + 6:02d}-phone-advent", full=False)
        browser.close()
    server.should_exit = True


if __name__ == "__main__":
    main()
