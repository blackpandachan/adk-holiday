"""The playground starter workflow runs offline, and loads the way `adk web playground` loads it."""
import json

from playground.elf_postcard.workflow import build
from tests.fakes import Harness, SchemaLlm, install_services, messages

ANSWERS = {
    "Greeting": {"headline": "Season's Spreadsheets", "message": "May your cells balance. Cheers!"},
    "CreativeBrief": {"title": "Postcard", "description": "elves balancing ledgers by the fire",
                      "image_prompt": "elves by a fire", "color_palette": ["red"],
                      "visual_style": "gouache", "aspect_ratio": "3:2"},
}


async def test_text_only_by_default_and_no_image_spend():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=ANSWERS)
    h = Harness(build(model_for=lambda role: llm))
    text = "\n".join(messages(await h.start("a postcard for Finance")))
    assert "Season's Spreadsheets" in text and sorted(llm.calls) == ["CreativeBrief", "Greeting"]
    assert svc.images.calls == []


async def test_image_flag_draws_one_picture():
    svc = install_services()
    h = Harness(build(model_for=lambda role: SchemaLlm(calls=[], answers=ANSWERS)))
    await h.start(json.dumps({"to": "Finance", "image": True}))
    assert len(svc.images.calls) == 1
    assert (await h.artifact("postcard.png")) is not None


async def test_bad_input_stops_before_any_model_call():
    install_services()
    llm = SchemaLlm(calls=[], answers=ANSWERS)
    h = Harness(build(model_for=lambda role: llm))
    assert "Invalid form input" in "\n".join(messages(await h.start('{"colour": "red"}')))
    assert llm.calls == []
