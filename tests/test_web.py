"""The local workshop web app, end to end over HTTP with a fake model and fake images."""
import json

import pytest
from fastapi.testclient import TestClient

from holiday_workshop.web.server import create_app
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
            "action_figure", "holiday_comic", "card_pack", "snowball_showdown", "photo_booth", "nice_list"}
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
    from holiday_workshop import render
    monkeypatch.setattr(render, "_has_ttf", lambda: False)
    assert render.safe_text("appliqué “bells” — naïve…") == 'applique "bells"  -  naive...'


def test_bundled_fonts_keep_accents():
    from holiday_workshop.render import safe_text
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


def test_graph_endpoint_is_the_real_adk_graph(client_for):
    """The web app draws Workflow.graph: every node and edge, loops set aside as back edges."""
    from holiday_workshop.workflows.registry import WORKFLOWS
    from holiday_workshop.workflows import sneaker_lab
    from tests.fakes import SchemaLlm
    c = client_for(SchemaLlm(calls=[], answers={}))
    for wf in WORKFLOWS:
        g = c.get(f"/api/graph/{wf['id']}").json()
        ids = {n["id"] for n in g["nodes"]}
        assert g["nodes"][0]["id"] == "__START__" and g["nodes"][0]["col"] == 0
        assert all(e["from"] in ids and e["to"] in ids for e in g["edges"])
        cols = {n["id"]: n["col"] for n in g["nodes"]}
        assert all(cols[e["to"]] > cols[e["from"]] for e in g["edges"] if not e["back"]), wf["id"]
    g = c.get("/api/graph/sneaker_lab").json()
    real = {n.name for n in sneaker_lab.build().graph.nodes}
    assert {n["id"] for n in g["nodes"]} == real
    assert [(e["from"], e["to"]) for e in g["edges"] if e["back"]] == [("sneaker_lab_check", "sneaker_lab_make")]
    assert c.get("/api/graph/nope").status_code == 404


def test_photo_slots_are_sent_by_name_and_reach_the_model(client_for):
    """photo_<slot> fields arrive as labelled references, in the order the slots are declared."""
    from holiday_workshop.images import tiny_png
    from holiday_workshop.services import get_services
    from tests.fakes import SchemaLlm
    from tests.test_photos import BOOTH
    with client_for(SchemaLlm(calls=[], answers=BOOTH)) as c:
        info = c.get("/api/info").json()
        booth = next(w for w in info["workflows"] if w["id"] == "photo_booth")
        assert [s["role"] for s in booth["photos"]] == ["source", "add_1", "add_2"]
        r = c.post("/api/runs", data={"workflow": "photo_booth", "form": '{"edit": "santa hat"}'},
                   files=[("photo_source", ("dog.png", tiny_png("dog"), "image/png")),
                          ("photo_add_1", ("hat.png", tiny_png("hat"), "image/png"))])
        events, status = read_stream(c, r.json()["run_id"])
        assert status == "done", events
        call = get_services().images.calls[-1]
        assert call["n_refs"] == 2 and call["labels"][1].startswith("ADD-IN 1")
        bad = c.post("/api/runs", data={"workflow": "photo_booth"},
                     files=[("photo_nope", ("x.png", tiny_png("x"), "image/png"))])
        assert bad.status_code == 400


def test_every_form_field_has_a_hover_tip(client_for):
    """help.js must cover every field the web app shows, so no field appears without a ? tip."""
    import re
    from pathlib import Path
    from tests.fakes import SchemaLlm
    static = Path(__file__).resolve().parents[1] / "holiday_workshop" / "web" / "static"
    keys = set(re.findall(r'^\s*"?([a-z_.]+)"?:\s*"', (static / "help.js").read_text(), re.M))
    c = client_for(SchemaLlm(calls=[], answers={}))
    missing = [f"{w['id']}.{f['name']}" for w in c.get("/api/info").json()["workflows"]
               for f in w["fields"] if f["name"] not in keys and f"{w['id']}.{f['name']}" not in keys]
    assert not missing, f"add hints to help.js for: {missing}"
    page = c.get("/").text
    assert 'id="tab-help"' in page and 'src="help.js"' in page


def test_every_workshop_tile_has_hero_art(client_for):
    """Each workflow tile on the home grid shows a picture: a recorded demo or a fallback that loads."""
    import re
    from pathlib import Path
    from tests.fakes import SchemaLlm
    js = (Path(__file__).resolve().parents[1] / "holiday_workshop" / "web" / "static" / "app.js").read_text()
    fallback = dict(re.findall(r'(\w+): "(api/cards/bosses/[^"]+)"', js.split("const ART_FALLBACK", 1)[1].split("};", 1)[0]))
    c = client_for(SchemaLlm(calls=[], answers={}))
    info = c.get("/api/info").json()
    for wf in info["workflows"]:
        demo = info["demos"].get(wf["id"], {})
        url = demo.get("art") or demo.get("cover") or fallback.get(wf["id"])
        assert url, f"{wf['id']} has no tile art"
        r = c.get(f"/{url}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/"), (wf["id"], url)
        assert len(r.content) < 600_000, f"{wf['id']} tile art is heavy: {url}"
