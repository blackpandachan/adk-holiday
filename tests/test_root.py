from forever_festive.workflows import root
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages
from tests.test_holiday_legends import ANSWERS


async def test_routes_by_challenge_id():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=ANSWERS)
    h = Harness(root.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"challenge_id": "holiday_legends", "display_name": "Ivy"}'))
    assert result["challenge_id"] == "holiday_legends" and result["title"] == "Ivy"
    assert len(svc.images.calls) == 1


async def test_unknown_challenge_rejected():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers={})
    h = Harness(root.build(model_for=lambda r: llm))
    events = await h.start('{"challenge_id": "time_machine"}')
    assert final_output(events) is None and llm.calls == []
    assert any("Challenges:" in m for m in messages(events))


def test_adk_web_agent_modules_import():
    import importlib
    for name in ["forever_festive", "sneaker_lab", "holiday_legends", "multiverse", "ugly_sweater", "snow_globe"]:
        mod = importlib.import_module(f"agents.{name}.agent")
        assert mod.app.root_agent is not None
