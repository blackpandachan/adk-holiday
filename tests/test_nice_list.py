"""Naughty or Nice Tribunal: Decisions API answers route the graph. No network."""
import json

from google.genai import types

from forever_festive.decisions import FakeDecider, parse_answer, score
from forever_festive.images import tiny_png
from forever_festive.workflows import nice_list
from tests.fakes import Harness, SchemaLlm, final_output, install_services

LETTER = {"SantaLetter": {"title": "Dear Comet Kowalski", "letter": "My Nice-o-Meter read 83 percent.",
                          "ps": "Leave cookies."}}
FORM = {"defendant": "Comet", "department": "IT", "confession": "I fixed the printer for everyone.",
        "judge": "santa"}


def _run(overrides, form=FORM, photos=()):
    svc = install_services()
    svc.decider = FakeDecider(overrides=overrides)
    llm = SchemaLlm(calls=[], answers=LETTER)
    h = Harness(nice_list.build(model_for=lambda r: llm))
    return svc, llm, h


def _nodes(events):
    return [e.node_info.path.split("/")[-1].split("@")[0] for e in events
            if getattr(e, "node_info", None) and e.node_info.path and e.output is not None]


async def test_nice_verdict_draws_the_gift_and_asks_once():
    svc, llm, h = _run({"nice": 0.9, "gift": "speedcat", "reindeer": "comet", "lettering": 0.05})
    events = await h.start(json.dumps(FORM))
    result = final_output(events)
    nodes = _nodes(events)
    assert "nice_list_gift_art" in nodes and "nice_list_coal_art" not in nodes
    assert "nice_list_appeal" not in nodes
    assert len(svc.decider.calls) == 2  # tribunal + elf QA
    assert set(svc.decider.calls[0]["questions"]) >= {"nice", "naughtiness", "reindeer", "gift"}
    assert "Santa Claus" in svc.decider.calls[0]["questions"]["nice"]["instructions"]
    prompt = svc.images.calls[0]["prompt"]
    assert "Speedcat OG" in prompt and "gift box" in prompt and "Comet the reindeer" in prompt
    assert result["artwork"]["filename"] == "certificate.png"
    names = [a["filename"] for a in result["extra_artifacts"]]
    assert names[:2] == ["nice-o-meter.gif", "verdict-stamp.gif"] and "readout.png" in names
    assert llm.calls == ["SantaLetter"]


async def test_close_call_goes_to_appeal_then_coal():
    svc, _, h = _run({"nice": 0.5, "nice_on_appeal": 0.2, "mercy": "cookies", "lettering": 0.05})
    nodes = _nodes(await h.start(json.dumps(FORM)))
    assert nodes.index("nice_list_appeal") < nodes.index("nice_list_coal_art")
    assert "stocking" in svc.images.calls[0]["prompt"]
    assert len(svc.decider.calls) == 3


async def test_lettering_in_the_picture_redraws_once():
    svc, _, h = _run({"nice": 0.95, "lettering": 0.9})
    events = await h.start(json.dumps(FORM))
    assert final_output(events) is not None
    assert len(svc.images.calls) == 2  # one redraw, never a second
    assert "no letters, numbers, logos" in svc.images.calls[1]["prompt"]


async def test_photos_are_judged_and_add_questions():
    svc, _, h = _run({"nice": 0.9, "lettering": 0.0})
    s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
    h.session_id = s.id
    msg = types.Content(role="user", parts=[
        types.Part(text=json.dumps({**FORM, "photos": ["defendant", "evidence"]})),
        *(types.Part.from_bytes(data=tiny_png(n), mime_type="image/png") for n in ("me", "desk"))])
    assert final_output(await h._run(msg)) is not None
    first = svc.decider.calls[0]
    assert first["images"] == 2 and {"exhibit", "festive_look"} <= set(first["questions"])
    assert "DEFENDANT from the attached photo" in svc.images.calls[0]["prompt"]


async def test_plain_text_is_the_confession():
    svc, _, h = _run({"nice": 0.9, "lettering": 0.0})
    assert final_output(await h.start("I borrowed everyone's stapler")) is not None
    assert "stapler" in svc.decider.calls[0]["text"]


def test_score_answers_parse_like_the_api():
    q = score("How naughty?", ["angelic", "naughty"])
    a = parse_answer({"type": "score", "score": 0.8, "probabilities": {"0": 0.2, "1": 0.8},
                      "legend": {"0": "angelic", "1": "naughty"}, "confidence": 0.8}, q)
    assert a.level == "naughty" and a.public()["probabilities"] == {"naughty": 0.8, "angelic": 0.2}
