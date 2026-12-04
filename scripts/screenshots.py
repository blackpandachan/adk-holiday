"""Capture the workshop web app for docs/gallery/ui, in the order a first-time user meets it. Free.

    uv sync --group screenshots
    uv run python scripts/screenshots.py

Starts the app on a free local port with no model behind it, seeds a temporary output folder
with the recorded demos (so Runs & traces and the Gallery have content), and drives it with
Playwright through: home, advent calendar, a workflow page with a tip open, a run in progress,
the result, Behind the AI, the human-in-the-loop pick, every other workflow's finished run,
Runs & traces, a saved run, the Gallery, Help & FAQ, the presenter tour and two phone views.
Writes JPEGs (max 1600 px wide) named NN-<screen>-<date>.jpg to docs/gallery/ui/ (or --out), replacing
the old set, then points the README and docs links at the new files.
Uses /opt/pw-browsers/chromium (or CHROMIUM_PATH) if Playwright's own browser is missing.
"""
from __future__ import annotations

import argparse
import re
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
from PIL import Image
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEMOS = ROOT / "holiday_workshop" / "web" / "static" / "demos"
# Finished-run pages for the workflows the main walkthrough (Design Studio) doesn't cover.
OTHERS = ["holiday_legends", "action_figure", "holiday_comic", "snow_globe", "multiverse", "nice_list"]
KEEP = {"adk-dev-ui.jpg"}  # captured by hand from `adk web` (see docs/gallery/README.md)


def seed_outputs(out: Path) -> None:
    """Put the recorded demos in a temporary output folder: Runs & traces and the Gallery list them."""
    for i, run in enumerate(sorted(DEMOS.glob("*/run.json"))):
        data = json.loads(run.read_text())
        data["started"] = time.time() - 600 * (i + 1)
        dest = out / data["workflow"] / data["session_id"][:8]
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "run.json").write_text(json.dumps(data))
        for f in run.parent.iterdir():
            if f.suffix in (".jpg", ".gif"):
                shutil.copyfile(f, dest / f"{f.stem}-v0{f.suffix}")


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


# The sticky header repeats in full-page shots, and the status bar shows practice mode. Added on
# every page load (not at shot time) so the layout doesn't shift after we scroll.
SHOT_CSS = ("document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style');"
            " s.textContent = '.top{position:static} .status{display:none} html{scroll-behavior:auto!important}'; document.head.append(s); });")


def load_lazy_images(page: Page) -> None:
    """Full-page shots don't scroll, so loading="lazy" images below the fold would stay blank
    (the Snowball Showdown tile did). Scroll through once so they start loading, scroll back."""
    y = page.evaluate("window.scrollY")
    page.evaluate("""async () => {
        for (let top = 0; top < document.body.scrollHeight; top += innerHeight / 2) {
            window.scrollTo(0, top); await new Promise(r => setTimeout(r, 60));
        }
    }""")
    page.evaluate(f"window.scrollTo(0, {y})")


# Waits until the page has stopped changing: web fonts loaded, every <img> fully downloaded and
# decoded (all of them on a full-page shot, the ones on screen otherwise), and every finite CSS animation or transition (fade-ins, slide-ins, smooth scrolls) done.
# Looping animations (the snow, a pulsing node) never finish, so they are skipped. Returns the
# images that still failed, so a half-rendered capture fails loudly instead of landing in the docs.
SETTLE_JS = """async (full) => {
    const inShot = i => { if (full) return true; const r = i.getBoundingClientRect();
        return r.width > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; };
    const wait = (p, ms) => Promise.race([p, new Promise(r => setTimeout(r, ms))]);
    await wait(document.fonts.ready, 5000);
    if (full) document.querySelectorAll('img[loading=lazy]').forEach(i => { i.loading = 'eager'; });
    const imgs = [...document.images].filter(i => (i.currentSrc || i.src) && inShot(i));
    await wait(Promise.all(imgs.map(i => i.complete ? i.decode().catch(() => {})
        : new Promise(r => { i.addEventListener('load', r); i.addEventListener('error', r); })
            .then(() => i.decode().catch(() => {})))), 15000);
    for (let round = 0; round < 5; round++) {
        const finite = document.getAnimations().filter(a => a.playState === 'running'
            && a.effect && a.effect.getComputedTiming().iterations !== Infinity);
        if (!finite.length) break;
        await wait(Promise.all(finite.map(a => a.finished.catch(() => {}))), 4000);
    }
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    return imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.currentSrc || i.src);
}"""


def settle(page: Page, name: str, full: bool) -> None:
    for _ in range(3):  # a list that re-renders can swap an image mid-load: look again before failing
        broken = page.evaluate(SETTLE_JS, full)
        if not broken:
            return
        page.wait_for_timeout(1500)
    if broken:
        raise SystemExit(f"{name}: {len(broken)} image(s) did not load: {broken[:5]}")


class Shots:
    def __init__(self, out: Path):
        self.out, self.n, self.made = out, 0, {}
        self.stamp = time.strftime("%Y%m%d")  # dated names: GitHub and browsers never show a cached old shot

    def __call__(self, page: Page, name: str, full: bool = True) -> None:
        self.n += 1
        if full:
            load_lazy_images(page)
        settle(page, name, full)
        png = self.out / f"{self.n:02d}-{name}-{self.stamp}.png"
        self.made[name] = png.with_suffix(".jpg").name
        page.screenshot(path=str(png), full_page=full)
        img = Image.open(png).convert("RGB")
        if img.width > 1600:
            img = img.resize((1600, round(img.height * 1600 / img.width)), Image.LANCZOS)
        path = png.with_suffix(".jpg")
        img.save(path, "JPEG", quality=84, optimize=True, progressive=True)
        png.unlink()
        print(f"  {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")


def open_hash(page: Page, base: str, hash_: str, fast: bool = True) -> None:
    page.goto(f"{base}{'?fast' if fast else ''}#{hash_}")
    page.reload()


def wait_done(page: Page) -> None:
    page.wait_for_selector("body[data-run='done']", timeout=90_000)
    page.wait_for_timeout(1200)  # images and GIFs settle


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "gallery" / "ui")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for old in args.out.glob("*.jpg"):
        if old.name not in KEEP:
            old.unlink()
    tmp = Path(tempfile.mkdtemp(prefix="festive-shots-"))
    os.environ["FESTIVE_OUTPUT_DIR"] = str(tmp)
    seed_outputs(tmp)

    from holiday_workshop.web.server import create_app
    from tests.fakes import SchemaLlm, install_services
    install_services()
    app = create_app(model_for=lambda role: SchemaLlm(calls=[], answers={}))
    port = free_port()
    server = serve(app, port)
    base = f"http://127.0.0.1:{port}/"
    shot = Shots(args.out)

    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception:  # noqa: BLE001 - browsers not downloaded: use a local Chrome/Chromium
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH")
                                         or "/opt/pw-browsers/chromium", args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=2)
        page.add_init_script(SHOT_CSS)

        # 1. Arriving: the workshop and the advent calendar.
        page.goto(base)
        page.wait_for_selector(".card img")
        page.wait_for_timeout(1500)
        shot(page, "workshop")
        page.click(".tabs >> text=24 Days of AI")
        page.wait_for_timeout(500)
        shot(page, "advent-calendar")

        # 2. A workflow page before running: the form, a field tip, the idle graph.
        open_hash(page, base, "w/sneaker_lab")
        page.wait_for_selector("#graph:not([hidden]) .gnode")
        page.focus("#fields .tip >> nth=2")
        page.wait_for_timeout(400)
        shot(page, "workflow-page-and-tips", full=False)

        # 3. A run in progress (normal replay speed), then the result and Behind the AI.
        open_hash(page, base, "demo/sneaker_lab", fast=False)
        page.wait_for_function("document.querySelectorAll('#graph-svg .gnode.done').length >= 6", timeout=90_000)
        page.wait_for_timeout(300)
        shot(page, "run-in-progress", full=False)
        wait_done(page)
        page.evaluate("document.querySelector('#result').scrollIntoView({block: 'start'})")
        page.wait_for_timeout(600)
        shot(page, "result-and-downloads", full=False)
        page.evaluate("document.querySelector('#behind').scrollIntoView({block: 'start'})")
        page.wait_for_timeout(400)
        shot(page, "behind-the-ai", full=False)
        page.evaluate("window.scrollTo(0, 0)")
        shot(page, "design-studio-full-run")

        # 4. Human in the loop: the Ugly Sweater pick, then its result.
        open_hash(page, base, "demo/ugly_sweater", fast=False)
        page.wait_for_selector("#ask:not([hidden]) .opt", timeout=60_000)
        page.evaluate("document.querySelector('#ask').scrollIntoView({block: 'center'})")
        page.wait_for_timeout(400)
        shot(page, "ugly-sweater-your-pick", full=False)
        wait_done(page)
        page.evaluate("window.scrollTo(0, 0)")
        shot(page, "ugly-sweater-full-run")

        # 5. Every other workflow, finished.
        for wf in OTHERS:
            if (DEMOS / wf / "run.json").exists():
                open_hash(page, base, f"demo/{wf}")
                wait_done(page)
                page.evaluate("window.scrollTo(0, 0)")
                shot(page, f"{wf.replace('_', '-')}-full-run")

        # 5b. Your photos: the photo tiles filled in, then a Photo Booth edit and "Edit this again".
        inputs = ROOT / "docs" / "gallery" / "photos" / "inputs"
        open_hash(page, base, "w/holiday_legends", fast=False)
        page.wait_for_selector("#photo-slots .ph-tile")
        page.set_input_files("#ph-star", str(inputs / "corgi.jpg"))
        page.set_input_files("#ph-place", str(inputs / "office.jpg"))
        page.evaluate("document.querySelector('#upload-wrap').scrollIntoView({block: 'center'})")
        page.wait_for_timeout(600)
        shot(page, "your-photos", full=False)
        if (DEMOS / "photo_booth" / "run.json").exists():
            open_hash(page, base, "demo/photo_booth")
            wait_done(page)
            page.evaluate("window.scrollTo(0, 0)")
            shot(page, "photo-booth-full-run")
            page.click("text=Edit this again")
            page.wait_for_selector("#ph-source", state="attached")
            page.wait_for_timeout(1500)
            page.evaluate("document.querySelector('#upload-wrap').scrollIntoView({block: 'center'})")
            shot(page, "photo-booth-edit-again", full=False)

        # 6. Afterwards: runs & traces, a saved run, the gallery, help.
        open_hash(page, base, "runs", fast=False)
        page.wait_for_selector(".run-row img")
        page.wait_for_timeout(800)
        shot(page, "runs-and-traces")
        page.click(".run-row >> nth=0")
        page.wait_for_selector("#result:not([hidden]) img")
        page.wait_for_timeout(1000)
        shot(page, "saved-run-replay", full=False)
        open_hash(page, base, "gallery", fast=False)
        page.wait_for_selector("#gallery img")
        page.wait_for_timeout(1500)
        shot(page, "gallery")
        open_hash(page, base, "help/graph", fast=False)
        page.wait_for_selector("#tab-help:not([hidden])")
        page.wait_for_timeout(400)
        shot(page, "help-and-faq")

        # 7. Presenting: the tour, mid-replay, with the graph lighting up.
        open_hash(page, base, "tour", fast=False)
        page.wait_for_selector("#tour-bar:not([hidden])")
        page.wait_for_selector("#graph-svg .gnode.done", timeout=30_000)
        wait_done(page)  # the whole replay, so the timeline and the result are complete
        page.click("#tour-pause")  # hold on this workflow while we shoot
        page.wait_for_timeout(1200)  # let the tour's own smooth scroll to the result finish
        page.evaluate("window.scrollTo(0, document.querySelector('#graph').getBoundingClientRect().top + scrollY - 170)")
        shot(page, "presenter-tour", full=False)

        # 8. On a phone.
        phone = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        phone.add_init_script(SHOT_CSS)
        phone.goto(base)
        phone.wait_for_selector(".card")
        phone.wait_for_timeout(1200)
        shot(phone, "phone-home", full=False)
        open_hash(phone, base, "demo/holiday_legends")
        wait_done(phone)
        phone.evaluate("document.querySelector('#result').scrollIntoView({block: 'start'})")
        phone.wait_for_timeout(500)
        shot(phone, "phone-result", full=False)
        browser.close()
    server.should_exit = True
    shutil.rmtree(tmp, ignore_errors=True)
    relink(shot.made)


def relink(made: dict[str, str]) -> None:
    """Point every ui/NN-name[-date].jpg link in the README and docs at the new capture."""
    pattern = re.compile(r"ui/\d\d-([a-z0-9-]+?)(?:-\d{8})?\.jpg")
    for md in [ROOT / "README.md", *(ROOT / "docs").rglob("*.md")]:
        text = md.read_text()
        new = pattern.sub(lambda m: f"ui/{made[m.group(1)]}" if m.group(1) in made else m.group(0), text)
        if new != text:
            md.write_text(new)
            print(f"  relinked {md.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
