from holiday_workshop.review import FakeReviewer
from holiday_workshop.schemas.contracts import ProductReview
from holiday_workshop.workflows import sneaker_lab
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages

BRIEF = {"title": "Frostbite Suede", "description": "Velvet suede with fur trim.",
         "image_prompt": "studio shot of a sneaker", "color_palette": ["red", "ivory"],
         "visual_style": "studio product", "aspect_ratio": "4:3"}


COPY = {"product_name": "Sleigh Speedcat", "tagline": "Even Santa needs an upgrade",
        "launch_copy": "Fast. Festive. Fictional.", "drop_date": "Christmas Eve"}


def hero_calls(svc):
    return [c for c in svc.images.calls if "/sneaker/" in c["operation_key"]]


def review(status, prompt=""):
    return ProductReview(status=status, silhouette_fidelity=0.5, color_accuracy=0.5,
                         theme_alignment=0.5, visual_quality=0.5, issues=["off"] if status != "pass" else [],
                         revision_prompt=prompt)


def setup(verdicts, image_limit=8):
    svc = install_services(image_limit=image_limit)
    svc.reviewer = FakeReviewer(verdicts=list(verdicts))
    llm = SchemaLlm(calls=[], answers={"CreativeBrief": BRIEF, "CampaignCopy": COPY})
    return svc, Harness(sneaker_lab.build(model_for=lambda r: llm))


async def test_pass_first_time_uses_one_image_and_reviewer_sees_the_image():
    svc, h = setup([review("pass")])
    result = final_output(await h.start('{"product_id": "palermo", "campaign": false}'))
    assert result["review_status"] == "pass" and result["image_operations_used"] == 1
    assert len(hero_calls(svc)) == 1
    assert svc.reviewer.seen[0]["generated_bytes"] > 0
    assert svc.images.calls[0]["model"] == "gemini-nano-banana-2.1"


async def test_one_revision_then_pass():
    svc, h = setup([review("revise", "make the sole thicker"), review("pass")])
    result = final_output(await h.start('{"product_id": "palermo", "campaign": false}'))
    assert result["review_status"] == "pass" and result["image_operations_used"] == 2
    assert len(hero_calls(svc)) == 2
    assert "make the sole thicker" in hero_calls(svc)[1]["prompt"]
    assert svc.ledger.wallet("emp-1")["used"] == 2


async def test_cycle_is_bounded_to_two_images():
    svc, h = setup([review("revise", "again"), review("revise", "again"), review("revise", "again")])
    result = final_output(await h.start('{"product_id": "palermo", "campaign": false}'))
    assert result["review_status"] == "private_draft"
    assert len(hero_calls(svc)) == 2


async def test_no_revision_when_only_one_credit_left():
    svc, h = setup([review("revise", "again")], image_limit=1)
    events = await h.start('{"product_id": "palermo", "campaign": false}')
    assert final_output(events)["review_status"] == "private_draft"
    assert len(hero_calls(svc)) == 1
    assert any("image limit nearly reached" in m for m in messages(events))


async def test_policy_block_never_produces_a_card():
    svc, h = setup([review("policy_block")])
    assert final_output(await h.start('{"product_id": "palermo", "campaign": false}')) is None


async def test_unknown_product_rejected_before_any_model_call():
    svc, h = setup([])
    events = await h.start('{"product_id": "air-something"}')
    assert final_output(events) is None and svc.images.calls == []


async def test_campaign_adds_two_colorways_copy_and_poster():
    svc, h = setup([review("pass")])
    result = final_output(await h.start('{"product_id": "palermo"}'))
    assert result["title"] == "Frostbite Suede"  # poster keeps the card name
    assert result["artwork"]["filename"] == "poster.png"
    cw = [c for c in svc.images.calls if "colorway" in c["operation_key"]]
    assert len(cw) == 2 and all(c["n_refs"] == 1 for c in cw)
    spin = [c for c in svc.images.calls if "spin-sheet" in c["operation_key"]]
    assert len(spin) == 1 and spin[0]["n_refs"] == 1 and spin[0]["aspect_ratio"] == "4:3"
    assert result["extra_artifacts"][0]["filename"] == "spin.gif"
    assert "colorways.gif" in [x["filename"] for x in result["extra_artifacts"]]
    assert result["image_operations_used"] == 4


async def test_spin_can_be_turned_off():
    svc, h = setup([review("pass")])
    result = final_output(await h.start('{"product_id": "palermo", "spin": false}'))
    assert result["artwork"]["filename"] == "poster.png"
    assert not [c for c in svc.images.calls if "spin" in c["operation_key"]]


async def test_campaign_can_be_turned_off():
    svc, h = setup([review("pass")])
    result = final_output(await h.start('{"product_id": "palermo", "campaign": false}'))
    assert result["artwork"]["filename"] == "card.png" and len(svc.images.calls) == 1


def test_drop_date_never_carries_a_year():
    # Seen live: the copywriter dated a December 2026 drop "January 1st, 2025".
    from holiday_workshop.workflows.sneaker_lab import CampaignCopy

    for raw, want in [("January 1st, 2025", "January 1st"), ("Dec 24 2026", "Dec 24"), ("Christmas Eve", "Christmas Eve")]:
        assert CampaignCopy(tagline="t", launch_copy="c", drop_date=raw).drop_date == want
