"""Capture screenshots of the workshop web app for docs/gallery/ui. Free: no model calls.

    uv sync --group screenshots
    uv run python scripts/screenshots.py

Starts the app on a free local port and drives it with Playwright (Chromium) through the
home page, the advent calendar, a replay of every recorded demo (real images from
scripts/record_demos.py), the Runs & traces tab and a phone view. Writes PNGs to
docs/gallery/ui/ (or --out). Uses CHROMIUM_PATH if Playwright's own browser is missing.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEMOS = ROOT / "forever_festive" / "web" / "static" / "demos"
ORDER = ["holiday_legends", "action_figure", "sneaker_lab", "holiday_comic", "snow_globe", "multiverse"]


def seed_history(out: Path) -> None:
    """Put the recorded demos in a temporary output folder so Runs & traces lists them."""
    for i, run in enumerate(sorted(DEMOS.glob("*/run.json"))):
        data = json.loads(run.read_text())
        data["started"] = time.time() - 600 * (i + 1)
        dest = out / data["workflow"] / data["session_id"][:8]
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "run.json").write_text(json.dumps(data))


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


def shoot(page: Page, out: Path, name: str, full: bool = True) -> None:
    page.add_style_tag(content=".top{position:static} .status{visibility:hidden}")  # sticky header repeats in full-page shots; status shows the fake key
    png = out / f"{name}.png"
    page.screenshot(path=str(png), full_page=full)
    # Repo copies are JPEGs at most 1600 px wide, so docs stay light.
    from PIL import Image
    img = Image.open(png).convert("RGB")
    if img.width > 1600:
        img = img.resize((1600, round(img.height * 1600 / img.width)), Image.LANCZOS)
    path = out / f"{name}.jpg"
    img.save(path, "JPEG", quality=84, optimize=True, progressive=True)
    png.unlink()
    print(f"  {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")


def replay(page: Page, base: str, wf: str) -> None:
    page.goto(f"{base}?fast#demo/{wf}")
    page.reload()
    page.wait_for_selector("body[data-run='done']", timeout=60_000)
    page.wait_for_timeout(1200)  # images and GIFs settle


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "gallery" / "ui")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="festive-shots-"))
    os.environ["FESTIVE_OUTPUT_DIR"] = str(tmp)
    seed_history(tmp)

    from forever_festive.web.server import create_app
    from tests.fakes import SchemaLlm, install_services
    install_services()
    app = create_app(model_for=lambda role: SchemaLlm(calls=[], answers={}))
    port = free_port()
    server = serve(app, port)
    base = f"http://127.0.0.1:{port}/"

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception:  # noqa: BLE001 - browsers not downloaded: use a local Chrome/Chromium
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH")
                                         or "/opt/pw-browsers/chromium", args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=2)
        page.goto(base)
        page.wait_for_selector(".card img")
        page.wait_for_timeout(1500)
        shoot(page, args.out, "01-workshop")
        page.click("text=24 Days of AI")
        page.wait_for_timeout(500)
        shoot(page, args.out, "02-advent-calendar")

        n = 3
        for wf in ORDER:
            if (DEMOS / wf / "run.json").exists():
                replay(page, base, wf)
                shoot(page, args.out, f"{n:02d}-{wf.replace('_', '-')}")
                n += 1

        if (DEMOS / "ugly_sweater" / "run.json").exists():  # the pick, then the result
            page.goto(f"{base}#demo/ugly_sweater")
            page.reload()
            page.wait_for_selector("#ask:not([hidden]) .opt", timeout=60_000)
            page.wait_for_timeout(500)
            shoot(page, args.out, f"{n:02d}-ugly-sweater-pick", full=False)
            page.wait_for_selector("body[data-run='done']", timeout=60_000)
            page.wait_for_timeout(1200)
            shoot(page, args.out, f"{n + 1:02d}-ugly-sweater-result")
            n += 2

        page.goto(f"{base}#runs")
        page.reload()
        page.wait_for_selector(".run-row img")
        page.wait_for_timeout(800)
        shoot(page, args.out, f"{n:02d}-runs-and-traces")

        page.goto(f"{base}?fast#tour")  # the presenter tour, mid-replay, with the graph lighting up
        page.reload()
        page.wait_for_selector("#tour-bar:not([hidden])")
        page.wait_for_selector("#graph-svg .gnode.done", timeout=30_000)
        page.wait_for_timeout(700)
        shoot(page, args.out, f"{n + 1:02d}-presenter-tour", full=False)
        n += 1

        phone = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        phone.goto(base)
        phone.wait_for_selector(".card")
        phone.wait_for_timeout(1200)
        shoot(phone, args.out, f"{n + 1:02d}-phone", full=False)
        browser.close()
    server.should_exit = True
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
