"""The local workshop web app, end to end over HTTP with a fake model and fake images."""
import json

import pytest
from fastapi.testclient import TestClient

from forever_festive.web.server import create_app
from tests.fakes import install_services
from tests.test_snow_globe import ANSWERS as GLOBE
from tests.test_ugly_sweater import make_llm


def read_stream(client, run_id, after=-1):
    events, status = [], None
    with client.stream("GET", f"/api/runs/{run_id}/events?after={after}") as r:
        name = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
                if name == "status":
                    status = data["status"]
                    break
                events.append(data)
                name = None
    return events, status


@pytest.fixture
def client_for():
    def make(llm):
        install_services()
        return TestClient(create_app(model_for=lambda role: llm))
    return make


def test_info_lists_workflows_and_24_doors(client_for):
    from tests.fakes import SchemaLlm
    with client_for(SchemaLlm(calls=[], answers={})) as c:
        info = c.get("/api/info").json()
        assert {w["id"] for w in info["workflows"]} == {
            "sneaker_lab", "holiday_legends", "multiverse", "ugly_sweater", "snow_globe",
            "action_figure", "holiday_comic", "card_pack", "snowball_showdown"}
        assert [d["day"] for d in info["advent"]] == list(range(1, 25))
        assert c.get("/").status_code == 200 and "North Pole Workshop" in c.get("/").text


def test_snow_globe_run_streams_steps_result_and_download(client_for):
    from tests.fakes import SchemaLlm
    with client_for(SchemaLlm(calls=[], answers=GLOBE)) as c:
        run_id = c.post("/api/runs", data={"workflow": "snow_globe",
                                           "form": json.dumps({"scene": "office", "product_id": ""})}).json()["run_id"]
        events, status = read_stream(c, run_id)
        assert status == "done", events
        kinds = [e["kind"] for e in events]
        assert "step" in kinds and "result" in kinds and kinds[-1] == "done"
        who = {e["who"] for e in events if e["kind"] == "step"}
        assert {"Stitch", "Tinsel"} <= who
        result = next(e for e in events if e["kind"] == "result")
        img = c.get(result["url"] + "&download=1")
        assert img.status_code == 200 and img.headers["content-type"] == "image/png"
        assert "attachment" in img.headers["content-disposition"]
        assert events[-1]["spend"]["images"] == 1
        assert any(i["final"] for i in c.get("/api/gallery").json()["items"])


def test_ugly_sweater_asks_then_resumes_after_reply(client_for):
    with client_for(make_llm()) as c:
        run_id = c.post("/api/runs", data={"workflow": "ugly_sweater", "form": "{}"}).json()["run_id"]
        events, status = read_stream(c, run_id)
        assert status == "waiting"
        ask = next(e for e in events if e["kind"] == "ask")
        assert len(ask["payload"]["verdicts"]) == 3
        assert c.post(f"/api/runs/{run_id}/reply", json={"text": "b"}).json() == {"ok": True}
        more, status = read_stream(c, run_id, after=events[-1]["seq"])
        assert status == "done", more
        assert any(e["kind"] == "result" for e in more)
        assert c.post(f"/api/runs/{run_id}/reply", json={"text": "a"}).status_code == 409


def test_rejects_unknown_workflow_and_bad_photo(client_for):
    from tests.fakes import SchemaLlm
    with client_for(SchemaLlm(calls=[], answers={})) as c:
        assert c.post("/api/runs", data={"workflow": "nope"}).status_code == 404
        r = c.post("/api/runs", data={"workflow": "snow_globe"},
                   files={"photo": ("x.gif", b"GIF89a", "image/gif")})
        assert r.status_code == 415
        assert c.get("/out/../pyproject.toml").status_code == 404


def test_card_text_without_fonts_drops_accents_not_letters(monkeypatch):
    from forever_festive import render
    monkeypatch.setattr(render, "_has_ttf", lambda: False)
    assert render.safe_text("appliqué “bells” — naïve…") == 'applique "bells"  -  naive...'


def test_bundled_fonts_keep_accents():
    from forever_festive.render import safe_text
    assert safe_text("appliqué “bells”") == "appliqué “bells”"


def test_persistent_run_is_saved_listed_and_replayable():
    """With persistence on (the real default), runs land in SQLite + files, so `adk web` and the
    Runs page can both show them afterwards."""
    from tests.fakes import SchemaLlm
    install_services()
    with TestClient(create_app(model_for=lambda role: SchemaLlm(calls=[], answers=GLOBE), persist=True)) as c:
        run_id = c.post("/api/runs", data={"workflow": "snow_globe", "form": "{}"}).json()["run_id"]
        events, status = read_stream(c, run_id)
        assert status == "done"
        result = next(e for e in events if e["kind"] == "result")
        art = result["result"]["artwork"]
        assert c.get(result["files"][f"{art['filename']}@{art['version']}"]).status_code == 200
        runs = c.get("/api/history").json()["runs"]
        assert runs[0]["workflow"] == "snow_globe" and runs[0]["title"] == "Speedcat Snowfall"
        full = c.get(f"/api/history/snow_globe/{run_id}").json()
        assert [e["kind"] for e in full["events"]][-1] == "done"
        assert "adk web --session_service_uri" in c.get("/api/info").json()["adk_web"]
        assert c.get("/api/history/snow_globe/..%2F..%2Fetc").status_code == 404
