"""Naughty or Nice Tribunal: Decisions API answers route the graph. No network."""
import json

from google.genai import types

from holiday_workshop.decisions import FakeDecider, parse_answer, score
from holiday_workshop.images import tiny_png
from holiday_workshop.workflows import nice_list
from tests.fakes import Harness, SchemaLlm, final_output, install_services

LETTER = {"SantaLetter": {"title": "Dear Comet Kowalski", "letter": "My Nice-o-Meter read 83 percent.",
                          "ps": "Leave cookies."}}
FORM = {"defendant": "Comet", "department": "IT", "confession": "I fixed the printer for everyone.",
        "judge": "santa"}


def _run(overrides, form=FORM, photos=()):
    svc = install_services()
    # Pin Frost's "on brief" check: unpinned, the fake hashes the (random) product name and about
    # 1 run in 7 drew an off-brief score, a redraw and an extra decider call (a flaky test).
    svc.decider = FakeDecider(overrides={"on_brief": 0.9, **overrides})
    llm = SchemaLlm(calls=[], answers=LETTER)
    h = Harness(nice_list.build(model_for=lambda r: llm))
    return svc, llm, h


def _nodes(events):
    return [e.node_info.path.split("/")[-1].split("@")[0] for e in events
            if getattr(e, "node_info", None) and e.node_info.path and e.output is not None]


async def test_nice_verdict_draws_the_gift_and_asks_once():
    svc, llm, h = _run({"nice": 0.9, "gift_style": "football", "reindeer": "comet", "lettering": 0.05})
    events = await h.start(json.dumps(FORM))
    result = final_output(events)
    nodes = _nodes(events)
    assert "nice_list_gift_art" in nodes and "nice_list_coal_art" not in nodes
    assert "nice_list_appeal" not in nodes
    assert len(svc.decider.calls) == 2  # tribunal + elf QA
    first = svc.decider.calls[0]
    assert set(first["questions"]) >= {"nice", "naughtiness", "reindeer", "gift_style"}
    assert first["images"] == 0  # the confession hearing sees text only
    assert "Santa Claus" in first["questions"]["nice"]["instructions"]
    assert '"confession": "I fixed the printer for everyone."' in first["text"]  # JSON fields by name
    prompt = svc.images.calls[0]["prompt"]
    assert any(n in prompt for n in ("FUTURE 10 Ultimate", "KING Ultimate", "Palermo"))  # a football shoe
    assert "gift box" in prompt and "Comet the reindeer" in prompt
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


async def test_exhibit_is_judged_alone_and_the_defendant_photo_is_only_drawn():
    svc, _, h = _run({"nice": 0.9, "lettering": 0.0, "exhibit": "mischief"})
    s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
    h.session_id = s.id
    msg = types.Content(role="user", parts=[
        types.Part(text=json.dumps({**FORM, "photos": ["defendant", "evidence"]})),
        *(types.Part.from_bytes(data=tiny_png(n), mime_type="image/png") for n in ("me", "desk"))])
    assert final_output(await h._run(msg)) is not None
    exhibit, hearing = svc.decider.calls[0], svc.decider.calls[1]
    assert exhibit["images"] == 1 and set(exhibit["questions"]) == {"exhibit"}  # only Exhibit A
    assert hearing["images"] == 0 and "a photo showing mischief" in hearing["text"]  # a named bucket
    assert all(c["images"] <= 1 for c in svc.decider.calls)  # the defendant photo is never judged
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


def test_readout_groups_answers_by_the_input_they_judged():
    st = {"decisions": {"exhibit": {"type": "choice", "confidence": 0.3, "choice": "cute",
                                    "probabilities": {"cute": 0.3, "other": 0.25}},
                        "nice": {"type": "noul", "confidence": 0.9, "p_yes": 0.9}},
          "qa": {"lettering": {"p_yes": 0.1}, "on_brief": {"p_yes": 0.95}}}
    rows = nice_list._readout_rows(st)
    sections = [r["section"] for r in rows if "section" in r]
    assert sections == ["Exhibit A photo", "Your confession", "The finished picture (Elf QA)"]
    assert rows[1]["close"] is True and rows[3]["close"] is False


def test_an_unsure_exhibit_is_reported_as_inconclusive():
    from holiday_workshop.decisions import Decision
    d = Decision(answers={"exhibit": parse_answer({"type": "choice", "probabilities": {"mischief": 0.4, "cute": 0.35, "other": 0.25}},
                                                  nice_list.EXHIBIT_QUESTION["exhibit"])})
    assert nice_list.exhibit_summary(d) == "a photo was submitted, but it is inconclusive"
