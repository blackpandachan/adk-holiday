"""Santa's Gift Check: story -> picture -> Decisions API on both. Answers route the graph. No network."""
import json

from google.genai import types

from holiday_workshop.decisions import FakeDecider
from holiday_workshop.images import tiny_png
from holiday_workshop.workflows import nice_list
from holiday_workshop.workflows.common import default_model_for
from tests.fakes import Harness, SchemaLlm, final_output, install_services

STORY = {"HolidayStory": {
    "title": "Maya and the Snow Goal",
    "story": "Maya practised free kicks against the garage door every snowy morning. In December she "
             "shared her sled with the new kid down the street, then hid her brother's mittens in "
             "the freezer. On Christmas Eve she wrote: 'Dear Santa, I want shoes that make the ball "
             "curl like magic.'",
    "scene": "Maya kicking a football at a snowy garage door while the new kid rides her sled behind her."}}
FORM = {"name": "Maya", "about": "Loves football. Shared her sled.", "elf_pick": "football"}


def _run(overrides, form=FORM):
    svc = install_services()
    svc.decider = FakeDecider(overrides={"picture_fits": 0.95, **overrides})
    llm = SchemaLlm(calls=[], answers=STORY)
    h = Harness(nice_list.build(model_for=lambda r: llm))
    return svc, llm, h


def _nodes(events):
    return [e.node_info.path.split("/")[-1].split("@")[0] for e in events
            if getattr(e, "node_info", None) and e.node_info.path and e.output is not None]


async def test_story_drives_the_picture_and_the_check_reads_both():
    svc, llm, h = _run({"nice": 0.9, "elf_pick": 0.85, "best_gift": "football"})
    events = await h.start(json.dumps(FORM))
    result = final_output(events)
    nodes = _nodes(events)
    assert nodes.index("nice_list_storyteller") < nodes.index("nice_list_illustrator") < nodes.index("nice_list_gift_check")
    assert "nice_list_swap" not in nodes
    assert llm.calls == ["HolidayStory"]  # one text call: the story
    prompt = svc.images.calls[0]["prompt"]
    assert "garage door" in prompt and "free kicks" in prompt  # the story drives the picture
    [check] = svc.decider.calls  # one Decisions request ...
    assert check["images"] == 1 and "curl like magic" in check["text"]  # ... with the story AND the picture
    assert set(check["questions"]) == {"nice", "picture_fits", "elf_pick", "best_gift"}
    assert "football boots" in check["questions"]["elf_pick"]["instructions"]
    assert result["artwork"]["filename"] == "certificate.png"
    assert result["description"].startswith("Maya practised")
    names = [a["filename"] for a in result["extra_artifacts"]]
    assert names[:2] == ["nice-o-meter.gif", "verdict-stamp.gif"] and "readout.png" in names


async def test_a_gift_that_does_not_fit_the_story_is_swapped():
    svc, _, h = _run({"nice": 0.8, "elf_pick": 0.1, "best_gift": "football"},
                     form={**FORM, "elf_pick": "basketball"})
    events = await h.start(json.dumps({**FORM, "elf_pick": "basketball"}))
    assert "nice_list_swap" in _nodes(events)
    swap = next(e.output for e in events if getattr(e, "node_info", None)
                and e.node_info.path and "nice_list_swap" in e.node_info.path and e.output)
    assert swap["from"] == "basketball shoes" and swap["to"] == "football boots"
    assert swap["gift"] in ("FUTURE 10 Ultimate", "KING Ultimate", "Palermo")
    assert final_output(events) is not None


async def test_unkind_deeds_get_coal_and_no_swap():
    svc, _, h = _run({"nice": 0.2, "elf_pick": 0.1, "best_gift": "running"})
    events = await h.start(json.dumps(FORM))
    nodes = _nodes(events)
    assert "nice_list_swap" not in nodes and final_output(events) is not None
    assert any("coal for now" in (e.content.parts[0].text or "") for e in events
               if e.content and e.content.parts)


async def test_a_picture_that_misses_the_story_is_redrawn_once():
    svc, llm, h = _run({"nice": 0.9, "elf_pick": 0.9, "picture_fits": 0.1})
    events = await h.start(json.dumps(FORM))
    assert final_output(events) is not None
    assert len(svc.images.calls) == 2  # one redraw, never a second
    assert len(svc.decider.calls) == 2  # checked again on the new picture
    assert "missed the story's moment" in svc.images.calls[1]["prompt"]
    assert llm.calls == ["HolidayStory"]  # the redraw reuses the same story


async def test_surprise_pick_rolls_a_gift_and_plain_text_is_the_facts():
    svc, _, h = _run({"nice": 0.9, "elf_pick": 0.9})
    assert final_output(await h.start("loves hiking and baked cookies for the neighbours")) is not None
    q = svc.decider.calls[0]["questions"]["elf_pick"]["instructions"]
    assert any(v[0] in q for v in nice_list.GIFTS.values())


async def test_the_star_photo_is_drawn_but_never_judged():
    svc, _, h = _run({"nice": 0.9, "elf_pick": 0.9})
    s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
    h.session_id = s.id
    msg = types.Content(role="user", parts=[
        types.Part(text=json.dumps({**FORM, "photos": ["star"]})),
        types.Part.from_bytes(data=tiny_png("me"), mime_type="image/png")])
    assert final_output(await h._run(msg)) is not None
    assert "STAR from the attached photo" in svc.images.calls[0]["prompt"]
    assert all(c["images"] == 1 for c in svc.decider.calls)  # only the illustration


def test_readout_lists_the_four_answers_and_a_redrawn_first_picture():
    yes = {"type": "noul", "confidence": 0.9, "p_yes": 0.9}
    d = {"nice": yes, "picture_fits": yes, "elf_pick": {"type": "noul", "confidence": 0.55, "p_yes": 0.45},
         "best_gift": {"type": "choice", "confidence": 0.7, "choice": "football",
                       "probabilities": {"football": 0.7, "running": 0.2}}}
    st = {"decisions": d, "checks": [{"picture_fits": {"type": "noul", "confidence": 0.8, "p_yes": 0.2}}, d],
          "elf": "Pip", "elf_pick": "running"}
    rows = nice_list._readout_rows(st)
    assert [r["section"] for r in rows if "section" in r] == ["First picture (redrawn)", "The story and the picture"]
    labels = [r["label"] for r in rows if "label" in r]
    assert labels[3] == "Pip's running shoes fit?" and rows[5]["close"] is True
    assert rows[-1]["answer"] == "football boots"


def test_the_storyteller_has_its_own_model_setting(monkeypatch):
    monkeypatch.setenv("FESTIVE_STORY_MODEL", "gemini-4-neon")
    install_services()
    assert default_model_for("storyteller") == "gemini-4-neon"
    assert default_model_for("copywriter") == "gemini-3.1-flash-lite"
