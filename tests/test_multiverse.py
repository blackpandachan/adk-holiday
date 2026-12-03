import pytest

from holiday_workshop.review import FakeReviewer
from holiday_workshop.schemas.contracts import ProductReview
from holiday_workshop.workflows import multiverse
from tests.fakes import Harness, SchemaLlm, final_output, install_services

BRIEF = {"title": "Neon Sleigh", "description": "RS-X in a neon city.", "image_prompt": "edit",
         "color_palette": ["magenta"], "visual_style": "cinematic", "aspect_ratio": "16:9"}


@pytest.mark.parametrize("universe", list(multiverse.UNIVERSES))
async def test_routes_to_exactly_one_director(universe):
    svc = install_services()
    seen = []
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": lambda req: (
        seen.append(req.config.system_instruction), BRIEF)[1]})
    h = Harness(multiverse.build(model_for=lambda r: llm))
    result = final_output(await h.start(f'{{"product_id": "rs-x", "universe": "{universe}"}}'))
    assert result["challenge_id"] == "multiverse" and result["review_status"] == "pass"
    assert len(seen) == 1 and multiverse.UNIVERSES[universe].split(":")[0] in str(seen[0])
    assert len(svc.images.calls) == 1 and svc.images.calls[0]["aspect_ratio"] == "16:9"
    assert result["extra_artifacts"][0]["filename"] == "push-in.gif"


async def test_invalid_universe_rejected_without_llm():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers={})
    h = Harness(multiverse.build(model_for=lambda r: llm))
    events = await h.start('{"product_id": "rs-x", "universe": "candyland-ish"}')
    assert final_output(events) is None and llm.calls == [] and svc.images.calls == []


async def test_reference_image_is_sent_when_catalog_has_it(tmp_path, monkeypatch):
    from holiday_workshop.images import tiny_png
    (tmp_path / "rs-x.jpg").write_bytes(tiny_png("ref"))
    monkeypatch.setenv("FESTIVE_CATALOG_DIR", str(tmp_path))
    svc = install_services()
    svc.reviewer = FakeReviewer()
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": BRIEF})
    h = Harness(multiverse.build(model_for=lambda r: llm))
    await h.start('{"product_id": "rs-x", "universe": "space"}')
    assert svc.images.calls[0]["n_refs"] == 1
    assert svc.reviewer.seen[0]["has_reference"] is True


async def test_failed_review_keeps_private_draft_without_regenerating():
    svc = install_services()
    svc.reviewer = FakeReviewer(verdicts=[ProductReview(
        status="revise", silhouette_fidelity=0.2, color_accuracy=0.5, theme_alignment=0.5,
        visual_quality=0.5, issues=["sole changed"], revision_prompt="fix sole")])
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": BRIEF})
    h = Harness(multiverse.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"product_id": "rs-x", "universe": "fantasy"}'))
    assert result["review_status"] == "private_draft" and len(svc.images.calls) == 1
