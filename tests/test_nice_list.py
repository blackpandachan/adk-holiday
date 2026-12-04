"""Santa's Gift Check: a cast story -> picture -> one Decisions API request on both. No network."""
import json
import random

from google.genai import types

from holiday_workshop.decisions import FakeDecider, parse_answer
from holiday_workshop.images import tiny_png
from holiday_workshop.workflows import nice_list
from holiday_workshop.workflows.common import default_model_for
from tests.fakes import Harness, SchemaLlm, final_output, install_services

CAST = [
    {"name": "Pip", "look": "a small penguin in a red scarf",
     "deeds": "Pip carried the lost elf's sack of letters all the way back to the post office.",
     "loves": "racing across the ice", "letter": "Dear Santa, I want to be even faster on the ice."},
    {"name": "Grizzle", "look": "a yeti in a green bobble hat",
     "deeds": "Grizzle swapped the cookie plate for rocks and blamed the reindeer.",
     "loves": "dancing at parties", "letter": "Dear Santa, I was perfectly good all year. Shoes for dancing please."},
    {"name": "Maya", "look": "a kid in a yellow coat",
     "deeds": "Maya popped the snowman's carrot nose off, then owned up and gave it back with a scarf.",
     "loves": "football in the snow", "letter": "Dear Santa, something for scoring goals in the snow."},
]
STORY = {"NiceListStory": {"title": "Christmas Eve at the Rink", "opening": "The rink glittered.",
                           "cast": CAST, "scene": "Pip, Grizzle and Maya on the ice, mid-deed."}}
NICE = {"c1_kind": 0.95, "c1_mischief": 0.03, "c1_amends": 0.05, "c1_gift": "running",
        "c2_kind": 0.05, "c2_mischief": 0.97, "c2_amends": 0.04, "c2_gift": "street_style",
        "c3_kind": 0.3, "c3_mischief": 0.9, "c3_amends": 0.92, "c3_gift": "football"}


def _run(overrides=None, seen=0.95):
    svc = install_services()
    svc.decider = FakeDecider(overrides={**{f"c{i}_seen": seen for i in (1, 2, 3)}, **NICE, **(overrides or {})})
    llm = SchemaLlm(calls=[], answers=STORY)
    h = Harness(nice_list.build(model_for=lambda r: llm))
    return svc, llm, h


def _nodes(events):
    return [e.node_info.path.split("/")[-1].split("@")[0] for e in events
            if getattr(e, "node_info", None) and e.node_info.path and e.output is not None]


def _state(h):
    return h.sessions.sessions[h.app.name][h.user_id][h.session_id].state["gift_check"]


async def test_one_request_checks_every_character_on_the_story_and_the_picture():
    svc, llm, h = _run()
    events = await h.start(json.dumps({"setting": "ice rink"}))
    result = final_output(events)
    nodes = _nodes(events)
    assert nodes.index("nice_list_storyteller") < nodes.index("nice_list_illustrator") < nodes.index("nice_list_gift_check")
    assert llm.calls == ["NiceListStory"]
    prompt = svc.images.calls[0]["prompt"]
    assert "lost elf's sack" in prompt and "cookie plate" in prompt  # the story drives the picture
    [check] = svc.decider.calls  # one Decisions request for the whole cast ...
    assert check["images"] == 1 and "Grizzle" in check["text"] and "perfectly good" in check["text"]
    assert len(check["questions"]) == 15  # ... 5 questions x 3 characters
    assert check["questions"]["c2_gift"]["type"] == "choice" and "other" in check["questions"]["c2_gift"]["criteria"]
    assert "not what their letter says" in check["questions"]["c2_kind"]["instructions"]
    verdicts = [r["verdict"] for r in _state(h)["results"]]
    assert verdicts == ["nice", "naughty", "amends"]
    # the final image is the clean scene: no card, no ratings stamped on it
    assert result["artwork"]["filename"] == "scene.png" or result["artwork"]["filename"].startswith("scene")
    names = [a["filename"] for a in result["extra_artifacts"]]
    assert names[:2] == ["santas-list.gif", "santas-list.png"]
    assert "Grizzle: Naughty, coal." in result["description"]


async def test_a_picture_missing_the_cast_is_redrawn_once():
    svc, llm, h = _run(seen=0.1)
    events = await h.start(json.dumps({}))
    assert final_output(events) is not None
    assert len(svc.images.calls) == 2 and len(svc.decider.calls) == 2  # one redraw, checked again
    assert "left characters out" in svc.images.calls[1]["prompt"]
    assert llm.calls == ["NiceListStory"]  # same story


async def test_nothing_on_the_shelf_fits_so_the_elves_knit_a_scarf():
    svc, _, h = _run({"c1_gift": "other"})
    await h.start(json.dumps({}))
    pip = _state(h)["results"][0]
    assert pip["style"] == "scarf" and pip["gift"] is None


async def test_the_storyteller_gets_rules_and_one_nice_and_one_naughty_brief():
    svc, _, h = _run()
    events = await h.start(json.dumps({"cast": "a grumpy yeti, my dog Biscuit"}))
    intake = next(e.output for e in events if getattr(e, "node_info", None) and e.node_info.path
                  and "intake" in e.node_info.path and isinstance(e.output, str))
    brief = json.loads(intake)
    assert [c["who"] for c in brief["cast"]][:2] == ["a grumpy yeti", "my dog Biscuit"]
    kinds = [c["secret_brief"] for c in brief["cast"]]
    assert nice_list.BRIEFS["nice"] in kinds and nice_list.BRIEFS["naughty"] in kinds
    assert len(brief["santas_rules"]) == 3
    assert all(c["loves"] for c in brief["cast"])  # a secret passion each, so the gift pick is checkable


async def test_the_star_photo_joins_the_cast_and_is_never_naughty():
    for seed in range(12):
        briefs = nice_list.cast_briefs(random.Random(seed), star=True)
        assert briefs[0] != "naughty" and "nice" in briefs and "naughty" in briefs
    svc, _, h = _run()
    s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
    h.session_id = s.id
    msg = types.Content(role="user", parts=[
        types.Part(text=json.dumps({"photos": ["star"]})),
        types.Part.from_bytes(data=tiny_png("me"), mime_type="image/png")])
    assert final_output(await h._run(msg)) is not None
    assert "attached photo" in svc.images.calls[0]["prompt"]
    assert all(c["images"] == 1 for c in svc.decider.calls)  # only the scene is judged


def test_passions_never_repeat_and_at_most_one_is_off_the_shelf():
    for seed in range(30):
        styles = nice_list.cast_passions(random.Random(seed))
        assert len(set(styles)) == 3 and styles.count("other") <= 1


def test_santas_rule_is_composed_in_code():
    assert nice_list.verdict_for(kind=0.9, mischief=0.1, amends=0.1) == "nice"
    assert nice_list.verdict_for(kind=0.9, mischief=0.8, amends=0.2) == "naughty"  # kindness doesn't cancel it
    assert nice_list.verdict_for(kind=0.1, mischief=0.8, amends=0.7) == "amends"
    assert nice_list.verdict_for(kind=0.2, mischief=0.2, amends=0.1) == "unproven"


def test_an_unsure_gift_pick_becomes_a_scarf():
    q = nice_list.check_questions(nice_list.NiceListStory.model_validate(STORY["NiceListStory"]))["c1_gift"]
    unsure = parse_answer({"type": "choice", "probabilities": {"running": 0.4, "outdoors": 0.35, "other": 0.25}}, q)
    assert nice_list.gift_for(unsure, random.Random(1)) == ("scarf", None)


def test_the_storyteller_has_its_own_model_setting(monkeypatch):
    monkeypatch.setenv("FESTIVE_STORY_MODEL", "gemini-4-neon")
    install_services()
    assert default_model_for("storyteller") == "gemini-4-neon"
    assert default_model_for("copywriter") == "gemini-3.1-flash-lite"
