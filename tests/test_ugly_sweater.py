import itertools

import pytest

from holiday_workshop.workflows import ugly_sweater
from tests.fakes import Harness, SchemaLlm, final_output, install_services, pending_requests


def make_llm():
    n = itertools.count()
    return SchemaLlm(calls=[], answers={
        "DesignerConcept": lambda req: {"title": f"Concept {next(n)}", "description": "Blinking reindeer."},
        "Judging": {"verdicts": [{"concept_id": c, "ugliness": 7, "comment": "Bold."} for c in "abc"],
                    "favourite": "b"},
        "CreativeBrief": {"title": "Sweater", "description": "Knit", "image_prompt": "a sweater",
                          "color_palette": ["red"], "visual_style": "studio", "aspect_ratio": "3:4"},
    })


async def start(h):
    events = await h.start('{"theme": "New Year", "absurdity": 5, "department_joke": "spreadsheets"}')
    [req] = pending_requests(events)
    return req


async def test_concepts_in_parallel_then_waits_without_spending():
    svc = install_services()
    llm = make_llm()
    h = Harness(ugly_sweater.build(model_for=lambda role: llm))
    interrupt_id, _, args = await start(h)
    assert sorted(llm.calls) == ["DesignerConcept"] * 3 + ["Judging"]
    assert [c["concept_id"] for c in args["payload"]["options"]["concepts"]] == ["a", "b", "c"]
    assert args["payload"]["favourite"] == "b"
    assert svc.images.calls == []


async def test_valid_pick_resumes_once_and_spends_one_credit():
    svc = install_services()
    h = Harness(ugly_sweater.build(model_for=lambda role: make_llm()))
    interrupt_id, inv, _ = await start(h)
    events = await h.resume(interrupt_id, inv, {"concept_id": "b"})
    result = final_output(events)
    assert result and result["challenge_id"] == "ugly_sweater"
    assert result["extra_artifacts"][0]["filename"] == "score-stamp.gif"
    assert len(svc.images.calls) == 1
    assert svc.ledger.wallet("emp-1")["used"] == 1


async def test_cancel_costs_nothing():
    svc = install_services()
    h = Harness(ugly_sweater.build(model_for=lambda role: make_llm()))
    interrupt_id, inv, _ = await start(h)
    events = await h.resume(interrupt_id, inv, {"cancel": True})
    assert final_output(events) is None
    assert svc.images.calls == []


async def test_forged_option_is_rejected_and_asked_again():
    svc = install_services()
    h = Harness(ugly_sweater.build(model_for=lambda role: make_llm()))
    interrupt_id, inv, _ = await start(h)
    events = await h.resume(interrupt_id, inv, {"concept_id": "z"})
    assert final_output(events) is None and svc.images.calls == []
    [(second_id, inv2, _)] = pending_requests(events)
    assert second_id != interrupt_id
    events = await h.resume(second_id, inv2, {"concept_id": "a"})
    assert final_output(events)["challenge_id"] == "ugly_sweater"
    assert len(svc.images.calls) == 1


@pytest.mark.parametrize("typed", ["b", "B)", "option b", "\"b\""])
async def test_free_text_reply_from_adk_web(typed):
    # adk web wraps whatever the person types as {"result": text}
    svc = install_services()
    h = Harness(ugly_sweater.build(model_for=lambda role: make_llm()))
    interrupt_id, inv, _ = await start(h)
    events = await h.resume(interrupt_id, inv, {"result": typed})
    assert final_output(events)["challenge_id"] == "ugly_sweater"
    assert len(svc.images.calls) == 1


async def test_favourite_is_the_highest_score():
    install_services()
    llm = make_llm()
    llm.answers["Judging"] = {"verdicts": [{"concept_id": c, "ugliness": u, "comment": "Bold."}
                                           for c, u in zip("abc", (7, 8, 9))], "favourite": "b"}
    h = Harness(ugly_sweater.build(model_for=lambda role: llm))
    _, _, args = await start(h)
    assert args["payload"]["favourite"] == "c"
