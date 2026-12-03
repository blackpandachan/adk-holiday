"""Failure paths and local-kit behaviour."""
import json

from google.genai import types

from holiday_workshop.images import AmbiguousImageOutcome, ImagePolicyBlock, ImageProviderError, tiny_png
from holiday_workshop.workflows import holiday_legends, multiverse, sneaker_lab, ugly_sweater
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages, pending_requests
from tests.test_holiday_legends import ANSWERS as LEGENDS
from tests.test_sneaker_lab import BRIEF as SNEAKER_BRIEF


async def test_card_and_image_are_saved_as_local_files(tmp_path, monkeypatch):
    monkeypatch.setenv("FESTIVE_OUTPUT_DIR", str(tmp_path))
    install_services()
    h = Harness(holiday_legends.build(model_for=lambda r: SchemaLlm(calls=[], answers=LEGENDS)))
    events = await h.start('{"display_name": "Ivy"}')
    files = sorted(p.name for p in (tmp_path / "holiday_legends").rglob("*.*"))
    assert files == ["card-holo-v0.gif", "card-reveal-v0.gif", "card-v0.png", "portrait-v0.png"]
    assert len(list((tmp_path / "binder" / "cards").glob("*.png"))) == 1  # in the binder too
    assert any("Saved to" in m and "card-v0.png" in m for m in messages(events))


async def test_every_image_prompt_carries_the_no_logo_guard():
    svc = install_services()
    h = Harness(holiday_legends.build(model_for=lambda r: SchemaLlm(calls=[], answers=LEGENDS)))
    await h.start('{"display_name": "Ivy"}')
    prompt = svc.images.calls[0]["prompt"]
    assert "plain and unbranded" in prompt and "no printed words" in prompt


async def test_legends_falls_back_to_drawn_avatar_when_image_fails():
    svc = install_services()
    svc.images.fail_with = ImagePolicyBlock("SAFETY")
    h = Harness(holiday_legends.build(model_for=lambda r: SchemaLlm(calls=[], answers=LEGENDS)))
    result = final_output(await h.start('{"display_name": "Ivy"}'))
    assert result is not None
    assert result["extra_artifacts"][-1]["filename"] == "portrait-fallback.png"
    assert svc.ledger.wallet("emp-1")["used"] == 1  # a blocked call is billed


async def test_unknown_model_gives_actionable_message_and_refunds_credit():
    svc = install_services()
    svc.images.fail_with = ImageProviderError("404 NOT_FOUND model", billed=False)
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": SNEAKER_BRIEF})
    h = Harness(sneaker_lab.build(model_for=lambda r: llm))
    events = await h.start('{"product_id": "palermo", "campaign": false}')
    assert final_output(events) is None
    assert any("isn't available with your credentials" in m for m in messages(events))
    assert svc.ledger.wallet("emp-1")["used"] == 0


async def test_timeout_is_not_retried_and_says_so():
    svc = install_services()
    svc.images.fail_with = AmbiguousImageOutcome("timeout")
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": SNEAKER_BRIEF})
    h = Harness(multiverse.build(model_for=lambda r: llm))
    events = await h.start('{"universe": "space"}')
    assert final_output(events) is None and len(svc.images.calls) == 1
    assert any("didn't answer in time" in m for m in messages(events))


async def test_uploaded_photo_becomes_the_reference():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": SNEAKER_BRIEF})
    h = Harness(sneaker_lab.build(model_for=lambda r: llm))
    s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
    h.session_id = s.id
    msg = types.Content(role="user", parts=[
        types.Part(text=json.dumps({"theme": "aurora", "campaign": False})),
        types.Part.from_bytes(data=tiny_png("my-shoe"), mime_type="image/png"),
    ])
    result = final_output(await h._run(msg))
    assert result["review_status"] == "pass"
    assert svc.images.calls[0]["n_refs"] == 1
    assert svc.reviewer.seen[0]["has_reference"] is True
    saved = await h.artifact("your-product.png")
    assert saved.inline_data.data == tiny_png("my-shoe")


async def test_sweater_image_failure_after_pick_is_friendly():
    from tests.test_ugly_sweater import make_llm, start
    svc = install_services()
    svc.images.fail_with = ImagePolicyBlock("SAFETY")
    h = Harness(ugly_sweater.build(model_for=lambda r: make_llm()))
    interrupt_id, inv, _ = await start(h)
    events = await h.resume(interrupt_id, inv, {"concept_id": "a", "cancel": False})
    assert final_output(events) is None
    assert any("safety filter" in m for m in messages(events))
