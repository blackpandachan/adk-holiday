"""Every app in `adk web agents`, live: the real ADK dev server, real Gemini, real images.

Starts `adk web agents` exactly as the README says, then talks to it over the same HTTP API its
dev UI uses (/run with the message parts the UI sends: text, attached photos as inline data, and
a typed answer to a pause as {"result": text} with functionCallEventId). Artifacts are fetched
back through the dev server, decoded and checked. Opt in with `pytest -m live`.
"""
from __future__ import annotations

import base64
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from tests.live.conftest import DRY, INPUTS, REPORT, ROOT, RUN_DIR, catalog_product, record
from tests.live.helpers import check_image, judge

pytestmark = pytest.mark.live
USER = "user"
ASK = "adk_request_input"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class AdkWeb:
    def __init__(self, base: str):
        self.base = base
        self.http = httpx.Client(base_url=base, timeout=600)

    def session(self, app: str) -> str:
        r = self.http.post(f"/apps/{app}/users/{USER}/sessions", json={})
        r.raise_for_status()
        return r.json()["id"]

    def run(self, app: str, sid: str, parts: list[dict], call_event_id: str | None = None) -> list[dict]:
        body = {"appName": app, "userId": USER, "sessionId": sid,
                "newMessage": {"role": "user", "parts": parts}}
        if call_event_id:
            body["functionCallEventId"] = call_event_id
        r = self.http.post("/run", json=body)
        assert r.status_code == 200, f"{app}: /run returned {r.status_code}: {r.text[:500]}"
        events = r.json()
        errors = [e.get("errorMessage") or e.get("errorCode") for e in events if e.get("errorCode") or e.get("errorMessage")]
        assert not errors, f"{app}: model/runner errors: {errors}"
        return events

    def send(self, app: str, sid: str, text: str, photos: list[str] = ()) -> list[dict]:
        parts = [{"text": text}]
        for name in photos:
            data = base64.b64encode((INPUTS / name).read_bytes()).decode()
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": data, "displayName": name}})
        return self.run(app, sid, parts)

    def answer(self, app: str, sid: str, events: list[dict], typed: str) -> list[dict]:
        """What the dev UI sends when you type an answer into a paused run's response box."""
        ev, call = pending(events)
        try:
            response = json.loads(typed)
            response = response if isinstance(response, dict) else {"result": typed}
        except ValueError:
            response = {"result": typed}
        part = {"functionResponse": {"id": call["id"], "name": call["name"], "response": response}}
        return self.run(app, sid, [part], call_event_id=ev["id"])

    def artifacts(self, app: str, sid: str) -> list[str]:
        return self.http.get(f"/apps/{app}/users/{USER}/sessions/{sid}/artifacts").json()

    def artifact_bytes(self, app: str, sid: str, name: str) -> bytes:
        r = self.http.get(f"/apps/{app}/users/{USER}/sessions/{sid}/artifacts/{name}")
        r.raise_for_status()
        part = r.json()
        data = part["inlineData"]["data"]  # url-safe base64, unpadded
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def texts(events: list[dict]) -> list[str]:
    return [p["text"] for e in events for p in ((e.get("content") or {}).get("parts") or []) if p.get("text")]


def pending(events: list[dict]) -> tuple[dict, dict]:
    for e in reversed(events):
        for p in (e.get("content") or {}).get("parts") or []:
            if (p.get("functionCall") or {}).get("name") == ASK:
                return e, p["functionCall"]
    raise AssertionError(f"expected the run to pause for an answer; last texts: {texts(events)[-3:]}")


def is_paused(events: list[dict]) -> bool:
    try:
        pending(events)
        return True
    except AssertionError:
        return False


@pytest.fixture(scope="module")
def adk():
    port = _free_port()
    out = RUN_DIR / "adk_web"
    ledger = RUN_DIR / "adk_web_ledger.db"
    env = {**os.environ, "FESTIVE_OUTPUT_DIR": str(out), "FESTIVE_LEDGER_PATH": str(ledger)}
    if not DRY:
        env.pop("FESTIVE_FAKE_IMAGES", None)
    adk_bin = Path(sys.executable).with_name("adk")
    log = open(RUN_DIR / "adk_web.log", "w")
    proc = subprocess.Popen([str(adk_bin), "web", "--port", str(port), "agents"], cwd=ROOT, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            if httpx.get(f"{base}/list-apps", timeout=2).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        if proc.poll() is not None:
            pytest.fail(f"adk web exited: {(RUN_DIR / 'adk_web.log').read_text()[-2000:]}")
        time.sleep(0.5)
    yield AdkWeb(base)
    proc.terminate()
    proc.wait(10)
    if ledger.exists():
        cap, reserved, spent = sqlite3.connect(ledger).execute(
            "SELECT cap_microusd, reserved_microusd, spent_microusd FROM event_budget").fetchone()
        n = sqlite3.connect(ledger).execute(
            "SELECT COUNT(*) FROM image_operation WHERE status IN ('completed','failed_billable')").fetchone()[0]
        REPORT["spend"]["adk_web"] = {"images": n, "usd": round(spent / 1e6, 3),
                                     **({"note": "dry run, placeholder images, nothing billed"} if DRY else {})}


def expect_images(adk: AdkWeb, app: str, sid: str, *names: str) -> dict[str, bytes]:
    """Names are matched by stem: the image model may answer in JPEG or PNG."""
    have = adk.artifacts(app, sid)
    def match(want: str) -> str | None:
        stem, ext = Path(want).stem, Path(want).suffix
        return next((a for a in have if Path(a).stem == stem and (ext != ".gif" or a.endswith(".gif"))), None)

    found = {n: match(n) for n in names}
    missing = [n for n, a in found.items() if a is None]
    assert not missing, f"{app}: missing artifacts {missing}; got {have}"
    files = {n: adk.artifact_bytes(app, sid, a) for n, a in found.items()}
    for n, data in files.items():
        check_image(data, f"{app}/{n}")
    record("adk_web", app, session=sid, artifacts=have)
    return files


def test_every_app_is_listed_and_has_a_graph(adk):
    apps = adk.http.get("/list-apps").json()
    expected = {"north_pole", "sneaker_lab", "holiday_legends", "multiverse", "ugly_sweater", "snow_globe",
                "holiday_comic", "action_figure", "card_pack", "snowball_showdown", "photo_booth"}
    assert expected <= set(apps)
    for app in expected:
        assert adk.http.get(f"/dev/apps/{app}/graph").status_code == 200, app
    assert adk.http.get("/dev-ui/").status_code == 200


def test_holiday_legends_with_star_and_place(adk):
    app, sid = "holiday_legends", adk.session("holiday_legends")
    events = adk.send(app, sid, json.dumps({"display_name": "Pixel Prancer", "archetype": "spreadsheet elf",
                                            "department": "Finance", "photos": ["star", "place"]}),
                      ["corgi.jpg", "office.jpg"])
    assert any("in your binder" in t for t in texts(events)), texts(events)[-2:]
    files = expect_images(adk, app, sid, "portrait.jpg", "card.png", "card-holo.gif", "card-reveal.gif")
    ok, why = judge("Image 1 is a reference photo of a dog. Does image 2 show the same kind of dog "
                    "(a corgi with similar colouring) as its main character?",
                    (INPUTS / "corgi.jpg").read_bytes(), files["portrait.jpg"])
    record("adk_web", app, likeness=why)
    assert ok, why


def test_sneaker_lab_review_loop(adk):
    app, sid = "sneaker_lab", adk.session("sneaker_lab")
    events = adk.send(app, sid, json.dumps({"product_id": catalog_product(), "theme": "christmas",
                                            "palette": "candy cane"}))
    checks = [e["output"] for e in events if (e.get("nodeInfo") or {}).get("path", "").split("/")[-1].startswith(
        "sneaker_lab_check") and e.get("output")]
    assert checks, f"Frost's product review never ran: {[(e.get('nodeInfo') or {}).get('path') for e in events]}"
    record("adk_web", app, reviews=checks)
    expect_images(adk, app, sid, "sneaker.jpg", "card.png", "poster.png", "spin.gif")


def test_multiverse_rebuilds_your_place(adk):
    app, sid = "multiverse", adk.session("multiverse")
    adk.send(app, sid, json.dumps({"product_id": catalog_product(), "universe": "gingerbread",
                                   "photos": ["place"]}), ["office.jpg"])
    expect_images(adk, app, sid, "hero.jpg", "card.png")


def test_ugly_sweater_pause_and_typed_pick(adk):
    app, sid = "ugly_sweater", adk.session("ugly_sweater")
    events = adk.send(app, sid, json.dumps({"theme": "new year's eve", "absurdity": 5, "photos": ["wearer"]}),
                      ["corgi.jpg"])
    _, call = pending(events)
    concepts = call["args"]["payload"]["options"]["concepts"]
    assert [c["concept_id"] for c in concepts] == ["a", "b", "c"]
    assert "sweater.jpg" not in adk.artifacts(app, sid), "nothing should be drawn before the pick"
    events = adk.answer(app, sid, events, "b")
    assert not is_paused(events), texts(events)[-2:]
    expect_images(adk, app, sid, "sweater.jpg", "card.png", "score-stamp.gif")


def test_snow_globe_with_figurines(adk):
    app, sid = "snow_globe", adk.session("snow_globe")
    adk.send(app, sid, json.dumps({"scene": "office", "dedication": "For the IT help desk",
                                   "photos": ["figurines"]}), ["corgi.jpg"])
    expect_images(adk, app, sid, "globe.jpg", "card.png", "shake.gif")


def test_action_figure_of_you(adk):
    app, sid = "action_figure", adk.session("action_figure")
    adk.send(app, sid, json.dumps({"figure_name": "Captain Corgi", "job": "IT help desk",
                                   "photos": ["star"]}), ["corgi.jpg"])
    expect_images(adk, app, sid, "figure.jpg", "figure-card.png", "unboxing.gif")


def test_holiday_comic_with_a_cast_photo(adk):
    app, sid = "holiday_comic", adk.session("holiday_comic")
    adk.send(app, sid, json.dumps({"department": "Finance", "premise": "secret santa chaos",
                                   "cast": "the office corgi", "photos": ["cast_1"]}), ["corgi.jpg"])
    expect_images(adk, app, sid, "comic.jpg", "comic-page.png", "panels.gif")


def test_photo_booth_compose_then_edit_again(adk):
    app, sid = "photo_booth", adk.session("photo_booth")
    adk.send(app, sid, "put the dog in a tiny wooden sleigh on the desk and dress the office for Christmas",
             ["office.jpg", "corgi.jpg"])
    first = expect_images(adk, app, sid, "edit-1.jpg")
    adk.send(app, sid, "now make it snow inside the office")
    second = expect_images(adk, app, sid, "edit-2.jpg")
    ok, why = judge("Image 1 is an office photo. Image 2 is an edit of it. Is image 2 clearly the same "
                    "office (same layout) with a dog in it?", (INPUTS / "office.jpg").read_bytes(),
                    first["edit-1.jpg"])
    record("adk_web", app, composition=why)
    assert ok, why
    ok, why = judge("Image 2 is an edit of image 1. Is it snowing or is there snow indoors in image 2, "
                    "while the scene is otherwise similar?", first["edit-1.jpg"], second["edit-2.jpg"])
    record("adk_web", app, second_edit=why)
    assert ok, why


def test_card_pack_booster(adk):
    app, sid = "card_pack", adk.session("card_pack")
    events = adk.send(app, sid, json.dumps({"pack": "booster", "department": "Footwear"}))
    have = adk.artifacts(app, sid)
    cards = [a for a in have if a.startswith("card-") and a.endswith(".png")]
    assert len(cards) == 3, f"expected three cards, got {have}; {texts(events)[-2:]}"
    for c in cards:
        check_image(adk.artifact_bytes(app, sid, c), f"{app}/{c}")
    record("adk_web", app, session=sid, artifacts=have)


def test_snowball_showdown_full_match(adk):
    app, sid = "snowball_showdown", adk.session("snowball_showdown")
    events = adk.send(app, sid, json.dumps({"opponent": "krampus"}))
    calls = ["aim special", "speed", "spirit", "wrap", "aim"]
    rounds = 0
    while is_paused(events):
        assert rounds < 5, "the match never ended"
        events = adk.answer(app, sid, events, calls[rounds])
        rounds += 1
    assert 1 <= rounds <= 2, rounds  # rounds alternate: round 2 is the rival's call
    assert any("Replay saved" in t for t in texts(events)), texts(events)[-2:]
    have = adk.artifacts(app, sid)
    gif = next((a for a in have if a.endswith(".gif")), None)
    assert gif, have
    check_image(adk.artifact_bytes(app, sid, gif), f"{app}/{gif}")
    record("adk_web", app, session=sid, artifacts=have, rounds=rounds)


def test_north_pole_router(adk):
    app, sid = "north_pole", adk.session("north_pole")
    events = adk.send(app, sid, json.dumps({"challenge_id": "time_machine"}))
    assert any("Challenges:" in t for t in texts(events))
    sid = adk.session(app)
    adk.send(app, sid, json.dumps({"challenge_id": "holiday_legends", "display_name": "Router Rudolph"}))
    expect_images(adk, app, sid, "portrait.jpg", "card.png")
