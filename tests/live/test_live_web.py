"""The workshop web app, live, through its real buttons: Playwright clicks, real Gemini, real images.

Each test opens a page, fills the form the way a person would (selects, text, photo tiles),
presses the button, waits for the elves, then checks what came back: the result images load,
every download button serves a real image file, Behind the AI has the trace and the spend line
shows real images on a real model. Then the card game (pack, showdown, trade), Photo Booth edits,
demo replays (no model calls), the advent doors, Runs & traces, the Gallery, the presenter tour
and opening a web run in ADK's own dev UI. Opt in with `pytest -m live`.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

from tests.live.conftest import DRY, INPUTS, REPORT, ROOT, RUN_DIR, catalog_product, record
from tests.live.helpers import check_image, judge

pytestmark = pytest.mark.live
playwright = pytest.importorskip("playwright.sync_api", reason="uv sync --group screenshots")
RUN_TIMEOUT = 300_000  # ms; the Design Studio campaign makes up to five images


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(live_env):
    import uvicorn

    from holiday_workshop.web.server import create_app

    app = create_app()  # the same app `festive-web` serves: real credentials, persisted runs
    assert app.state.shop.auth.ok, app.state.shop.auth.detail
    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/", app.state.shop
    spend = app.state.shop.services.ledger.budget()
    REPORT["spend"]["web"] = {"usd": round(spend["spent"], 3),
                              **({"note": "dry run, placeholder images, nothing billed"} if DRY else {})}
    srv.should_exit = True


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as pw:
        try:
            b = pw.chromium.launch()
        except Exception:  # noqa: BLE001 - Playwright's own browser not downloaded
            b = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or "/opt/pw-browsers/chromium",
                                   args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture
def page(browser, server, request):
    p = browser.new_page(viewport={"width": 1360, "height": 900})
    errors: list[str] = []
    p.on("console", lambda m: m.type == "error" and errors.append(m.text))
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.errors = errors
    yield p
    shots = RUN_DIR / "web-shots"
    shots.mkdir(parents=True, exist_ok=True)
    p.screenshot(path=str(shots / f"{request.node.name}.png"), full_page=True)
    p.close()
    real = [e for e in errors if "favicon" not in e]
    assert not real, f"browser console errors: {real}"


def goto(page, base: str, hash_: str, fast: bool = False) -> None:
    page.goto(f"{base}{'?fast' if fast else ''}#{hash_}")
    page.reload()  # hash routing runs on load


def fill(page, fields: dict) -> None:
    for name, value in fields.items():
        sel = f"#f-{name}"
        kind = page.eval_on_selector(sel, "e => e.tagName + ':' + (e.type || '')")
        if kind.startswith("SELECT"):
            page.select_option(sel, value)
        elif kind == "INPUT:checkbox":
            page.set_checked(sel, bool(value))
        else:
            page.fill(sel, ", ".join(value) if isinstance(value, list) else str(value))


def wait_run(page, wf: str, pick: str | None = None) -> str:
    """Wait for done; answer the pause by clicking an option if the workflow asks."""
    end = time.time() + RUN_TIMEOUT / 1000
    while time.time() < end:
        state = page.evaluate("document.body.dataset.run")
        if state == "done":
            return state
        if state == "error":
            raise AssertionError(f"{wf} failed: {page.inner_text('#timeline')[-800:]}")
        if pick and page.is_visible("#ask .opt"):
            page.click(f"#ask .opt[data-id='{pick}']")
            pick = None
        page.wait_for_timeout(1000)
    raise AssertionError(f"{wf} did not finish: {page.inner_text('#timeline')[-800:]}")


def check_result(page, base: str, wf: str, min_images: int = 1) -> dict[str, bytes]:
    page.wait_for_selector("#result:not([hidden]) img.hero-img")
    page.wait_for_function("[...document.querySelectorAll('#result img')].every(i => i.complete && i.naturalWidth > 0)",
                           timeout=30_000)
    spend = page.text_content("#spend") or ""
    m = re.search(r"Spent: (\d+) image", spend)
    assert m and int(m.group(1)) >= min_images, f"{wf}: {spend!r}"
    assert DRY or "nano-banana" in spend or "image" in spend.split(" on ")[-1], spend
    assert page.locator("#trace details").count() >= 2, f"{wf}: Behind the AI trace is empty"
    assert page.locator("#graph-svg .gnode.done").count() >= 2, f"{wf}: the agent graph never lit up"
    assert page.evaluate("!document.querySelector('#adk-hint').hidden"), f"{wf}: no 'open in adk web' hint"
    files: dict[str, bytes] = {}
    for link in page.locator("#result .downloads a").all():
        href = link.get_attribute("href")
        r = page.request.get(base + href)
        assert r.status == 200, f"{wf}: download {href} -> {r.status}"
        assert "attachment" in (r.headers.get("content-disposition") or ""), f"{wf}: {href} is not a download"
        name = link.get_attribute("download")
        files[name] = r.body()
        check_image(files[name], f"{wf}/{name}")
    assert files, f"{wf}: no download buttons"
    run_id = re.search(r"api/runs/([^/]+)/", page.locator("#result .downloads a").first.get_attribute("href")).group(1)
    record("web", wf, run=run_id, title=page.inner_text("#result h3"), spend=spend, downloads=sorted(files))
    return files


WORKFLOWS = [
    # (workflow, form fields, photo tiles, option to click when it pauses, min images)
    ("holiday_legends", {"display_name": "Comet Corgi", "department": "Finance", "q_move": "one huge snowball",
                         "q_spirit": "fox"}, {"star": "corgi.jpg", "place": "office.jpg"}, None, 1),
    ("sneaker_lab", {"theme": "christmas", "palette": "candy cane", "campaign": True,
                     "description": "Santa's race-day sneakers"}, {}, None, 3),
    ("multiverse", {"universe": "gingerbread"}, {"place": "office.jpg"}, None, 1),
    ("ugly_sweater", {"theme": "christmas", "wearer": "corgi", "absurdity": 5}, {"wearer": "corgi.jpg"}, "c", 1),
    ("snow_globe", {"scene": "office", "dedication": "For the IT help desk"}, {"figurines": "corgi.jpg"}, None, 1),
    ("action_figure", {"figure_name": "Captain Corgi", "job": "IT help desk"}, {"star": "corgi.jpg"}, None, 1),
    ("holiday_comic", {"department": "Footwear design", "premise": "secret santa chaos",
                       "cast": "the office corgi"}, {"cast_1": "corgi.jpg"}, None, 1),
]


@pytest.mark.parametrize("wf,fields,photos,pick,min_images", WORKFLOWS, ids=[w[0] for w in WORKFLOWS])
def test_make_one(page, server, wf, fields, photos, pick, min_images):
    base, _ = server
    goto(page, base, f"w/{wf}")
    page.wait_for_selector("#fields .field")
    if wf in ("sneaker_lab", "multiverse"):
        fields = {"product_id": catalog_product(), **fields}
    fill(page, fields)
    for role, name in photos.items():
        page.set_input_files(f"#ph-{role}", str(INPUTS / name))
    page.click("#make")
    wait_run(page, wf, pick)
    files = check_result(page, base, wf, min_images)
    if wf == "holiday_legends":
        portrait = next((v for k, v in files.items() if k.startswith("portrait")), None)
        assert portrait, sorted(files)
        ok, why = judge("Image 1 is a reference photo of a dog. Does image 2 show the same kind of dog (a corgi "
                        "with similar colouring) as its main character?", (INPUTS / "corgi.jpg").read_bytes(), portrait)
        record("web", wf, likeness=why)
        assert ok, why


def test_status_bar_says_live(page, server):
    base, _ = server
    page.goto(base)
    page.wait_for_selector("#status .ok")
    text = page.text_content("#status")
    assert "Ready" in text
    assert DRY or "Practice mode" not in text


def test_photo_booth_edit_then_edit_again(page, server):
    base, _ = server
    goto(page, base, "w/photo_booth")
    page.wait_for_selector("#ph-source", state="attached")
    page.set_input_files("#ph-source", str(INPUTS / "office.jpg"))
    page.set_input_files("#ph-add_1", str(INPUTS / "corgi.jpg"))
    fill(page, {"instruction": "put the dog from the second photo in a tiny wooden sleigh on the desk, "
                               "and dress the office for Christmas"})
    page.click("#make")
    wait_run(page, "photo_booth")
    first = check_result(page, base, "photo_booth")
    page.click("text=Edit this again")
    page.wait_for_function("document.querySelector('#ph-source').files.length === 1")
    fill(page, {"edit": "surprise", "instruction": "now make it snow inside the office"})
    page.click("#make")
    wait_run(page, "photo_booth")
    second = check_result(page, base, "photo_booth")
    edit1 = next(v for k, v in first.items() if k.startswith("edit-1"))
    edit2 = next((v for k, v in second.items() if k.startswith("edit-")), None)
    assert edit2 is not None, sorted(second)
    ok, why = judge("Image 2 is an edit of image 1. Is there snow falling or snow indoors in image 2, while it is "
                    "still recognisably the same office?", edit1, edit2)
    record("web", "photo_booth", second_edit=why)
    assert ok, why


def test_card_game_pack_showdown_trade(page, server):
    base, _ = server
    page.goto(base + "cards.html#packs")
    page.wait_for_selector("#open-pack:not([disabled])")
    page.click("#open-pack")
    page.click(".big-pack")
    # The pack is printed (and the announcer hypes it); then five cards stack up to flip.
    page.wait_for_selector(".scard, .opening-done:not([hidden])", timeout=RUN_TIMEOUT)
    assert page.locator(".scard").count() == 5, page.inner_text("#opening")
    page.click("text=Reveal all")
    page.locator(".scard:not(.gone)").first.click()
    page.wait_for_selector(".summary .sc img", timeout=30_000)
    page.wait_for_function("[...document.querySelectorAll('.summary img')].every(i => i.complete && i.naturalWidth > 0)")
    binder = page.request.get(base + "api/cards/binder").json()
    assert len(binder["cards"]) >= 5 and binder["packs_opened"] >= 1, binder
    card = binder["cards"][0]
    for kind in ("png", "thumb", "holo", "reveal"):
        r = page.request.get(f"{base}api/cards/card/{card['card_id']}/{kind}?download=1")
        assert r.status == 200, (kind, r.status)
        check_image(r.body(), f"card/{kind}")
    record("web", "card_pack", cards=[f"{c['name']} ({c['rarity']} {c['variant_label']}, grade {c['grade']})"
                                      for c in binder["cards"][:5]])
    page.get_by_role("button", name="Close", exact=True).click()

    # Snowball Showdown: a 3 v 3 friendly against a wild team, clicking Throw each turn.
    page.click(".tabs button[data-tab='showdown']")
    page.wait_for_selector("#sd-rivals .pick")
    page.click("#sd-go")
    turns, end = 0, time.time() + 420
    while time.time() < end and page.is_hidden("#sd-result"):
        live = page.locator("#sd-moves.live button:not([disabled])")
        if live.count():
            live.first.click()
            turns += 1
        page.wait_for_timeout(700)
    assert page.is_visible("#sd-result"), page.inner_text("#sd-feed")[:800]
    assert turns >= 2, turns
    page.wait_for_function("document.querySelector('#sd-result img').naturalWidth > 0", timeout=30_000)
    href = page.locator("#sd-result a").first.get_attribute("href")
    r = page.request.get(base.rstrip("/") + href if href.startswith("/") else base + href)
    assert r.status == 200
    check_image(r.body(), "showdown/replay.gif")
    record("web", "snowball_showdown", turns=turns, title=page.inner_text("#sd-result h2"))

    # Trade: trade a card away (it downloads and leaves the binder), then bring it back.
    r = page.request.post(f"{base}api/cards/card/{card['card_id']}/trade")
    assert r.status == 200
    trade = RUN_DIR / "trade-card.png"
    trade.write_bytes(r.body())
    page.click(".tabs button[data-tab='trade']")
    page.set_input_files("#import-file", str(trade))
    page.wait_for_selector("#import-result h2, #import-result .err")
    assert page.locator("#import-result .err").count() == 0, page.inner_text("#import-result")


def test_runs_and_traces_and_gallery_list_live_runs(page, server):
    base, _ = server
    goto(page, base, "runs")
    page.wait_for_selector(".run-row")
    rows = page.locator(".run-row").count()
    assert rows >= len(REPORT["web"]) - 2, (rows, list(REPORT["web"]))
    page.click(".run-row >> nth=0")
    page.wait_for_selector("#result:not([hidden]) img")
    page.wait_for_function("[...document.querySelectorAll('#result img')].every(i => i.complete && i.naturalWidth > 0)")
    assert page.locator("#trace details").count() >= 2
    goto(page, base, "gallery")
    page.wait_for_selector("#gallery img")
    page.wait_for_function("[...document.querySelectorAll('#gallery img')].every(i => i.complete && i.naturalWidth > 0)",
                           timeout=30_000)
    assert page.locator("#gallery img").count() >= 5


def test_demo_replays_make_no_model_calls(page, server):
    base, shop = server
    demos = page.request.get(base + "api/info").json()["demos"]
    assert len(demos) >= 8, sorted(demos)
    posts: list[str] = []
    page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
    before = shop.services.ledger.budget()["spent"]
    for wf in demos:
        goto(page, base, f"demo/{wf}", fast=True)
        page.wait_for_selector("body[data-run='done']", timeout=90_000)
        page.wait_for_function("[...document.querySelectorAll('#result img')].every(i => i.complete && i.naturalWidth > 0)",
                               timeout=30_000)
    assert posts == [], posts
    assert shop.services.ledger.budget()["spent"] == before


def test_every_advent_door_opens_a_workflow(page, server):
    base, _ = server
    doors = page.request.get(base + "api/info").json()["advent"]
    assert len(doors) == 24
    page.goto(base)
    page.click(".tabs >> text=24 Days of AI")
    for door in doors:
        page.click(f"button.door[aria-label^='Day {door['day']}:']")
        page.wait_for_selector("#run:not([hidden]) #fields .field")
        assert door["title"] in page.text_content("#run"), door
        for name, value in (door.get("preset") or {}).items():
            if page.locator(f"#f-{name}").count() and not isinstance(value, (list, bool)):
                assert page.input_value(f"#f-{name}") == str(value), (door["day"], name)
        page.click("#back")
        page.click(".tabs >> text=24 Days of AI")


def test_presenter_tour_plays(page, server):
    base, _ = server
    goto(page, base, "tour", fast=True)
    page.wait_for_selector("#tour-bar:not([hidden])")
    first = page.inner_text("#run-title")
    page.wait_for_function(f"document.querySelector('#run-title').textContent !== {first!r}", timeout=60_000)


def test_web_run_opens_in_adk_dev_ui(page, server):
    """The 'open this session in the ADK dev UI' link: same session store, real adk web."""
    base, shop = server
    run = REPORT["web"].get("holiday_legends", {}).get("run")
    if not run:
        pytest.skip("needs the holiday_legends web run first")
    from holiday_workshop.web.adk_dev_ui import artifact_dir, file_uri
    from holiday_workshop.web.server import session_db_url

    port = _free_port()
    log = open(RUN_DIR / "adk_web_for_web_runs.log", "w")
    proc = subprocess.Popen([str(Path(sys.executable).with_name("adk")), "web", "--port", str(port),
                             "--session_service_uri", session_db_url(),
                             "--artifact_service_uri", file_uri(artifact_dir()), "agents"],
                            cwd=ROOT, env={**os.environ}, stdout=log, stderr=subprocess.STDOUT)
    try:
        api = f"http://127.0.0.1:{port}"
        for _ in range(120):
            try:
                if httpx.get(f"{api}/list-apps", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
        s = httpx.get(f"{api}/apps/holiday_legends/users/user/sessions/{run}", timeout=30).json()
        assert len(s["events"]) >= 5, s
        arts = httpx.get(f"{api}/apps/holiday_legends/users/user/sessions/{run}/artifacts", timeout=30).json()
        assert "card.png" in arts, arts
        page.goto(f"{api}/dev-ui/?app=holiday_legends&session={run}&userId=user")
        page.wait_for_selector("text=holiday_legends", timeout=60_000)
        no_thanks = page.locator("button", has_text="No Thanks")  # ADK's telemetry prompt
        if no_thanks.count():
            no_thanks.first.click()
        page.wait_for_selector("text=card.png", timeout=60_000)  # the session's artifacts are listed
        page.wait_for_timeout(2000)
        page.screenshot(path=str(RUN_DIR / "adk-dev-ui-web-run.png"))
        record("web", "adk_dev_ui", session=run, events=len(s["events"]), artifacts=arts)
        page.errors.clear()  # the dev UI's own console noise is not ours to judge
    finally:
        proc.terminate()
        proc.wait(10)
