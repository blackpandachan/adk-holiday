"""Schema tests for forever_festive.schemas.contracts (docs/05: structured outputs)."""

import pytest
from pydantic import ValidationError

from forever_festive.schemas import contracts as c

ART = {"filename": "creation.png", "version": 0, "mime_type": "image/png"}
BRIEF = {
    "title": "Snow Runner",
    "description": "A frosty sneaker concept.",
    "image_prompt": "studio shot of a fictional sneaker on snow",
    "color_palette": ["#ffffff", "#c8102e"],
    "visual_style": "clean product photography",
}

# Every contract the four in-scope challenge specs propose.
SPEC_CONTRACTS = {
    "sneaker_lab": ["CreativeBrief", "ArtifactReference", "ProductReview", "CreationResult"],
    "ugly_sweater": ["ConceptSet", "ConceptSelection", "CreativeBrief", "CreationResult"],
    "holiday_legends": ["CharacterBrief", "PortraitResult", "Stats", "Lore", "CreationResult"],
    "multiverse": ["MultiverseBrief", "CreativeBrief", "ArtifactReference", "ProductReview", "CreationResult"],
}


@pytest.mark.parametrize("challenge,names", SPEC_CONTRACTS.items())
def test_every_spec_contract_exists(challenge, names):
    missing = [n for n in names if not hasattr(c, n)]
    assert not missing, f"{challenge} is missing {missing}"


def test_unknown_fields_rejected():
    with pytest.raises(ValidationError):
        c.ArtifactReference(**ART, bytes="AAAA")


def test_length_caps():
    with pytest.raises(ValidationError):
        c.ChallengeRequest(creation_id="x", challenge_id="multiverse", theme="t" * 81, style="s", description="d")
    with pytest.raises(ValidationError):
        c.ChallengeRequest(creation_id="x", challenge_id="not_a_challenge", theme="t", style="s", description="d")


# ---- review / approval replies

def test_revise_review_needs_prompt():
    scores = dict(silhouette_fidelity=0.5, color_accuracy=0.5, theme_alignment=0.5, visual_quality=0.5)
    with pytest.raises(ValidationError):
        c.ProductReview(status="revise", **scores)
    assert c.ProductReview(status="revise", revision_prompt="fix the sole", **scores)
    with pytest.raises(ValidationError):
        c.ProductReview(status="pass", **{**scores, "visual_quality": 1.2})


def _concepts():
    return c.ConceptSet(concepts=[c.Concept(concept_id=f"c{i}", title="T", description="D") for i in range(3)])


def test_concept_selection_exactly_one_choice():
    with pytest.raises(ValidationError):
        c.ConceptSelection()
    with pytest.raises(ValidationError):
        c.ConceptSelection(concept_id="c1", cancel=True)
    assert c.ConceptSelection(cancel=True).is_allowed(_concepts())
    assert c.ConceptSelection(concept_id="c1").is_allowed(_concepts())
    assert not c.ConceptSelection(concept_id="forged").is_allowed(_concepts())


def test_concept_set_needs_exactly_three():
    with pytest.raises(ValidationError):
        c.ConceptSet(concepts=_concepts().concepts[:2])


# ---- holiday legends

def _card(**portrait):
    return c.TradingCardContent(
        character=c.CharacterBrief(display_name="Kris", archetype="Navigator", traits=["brave"],
                                   appearance="red coat", signature_move="Sleigh Slide"),
        portrait=c.PortraitResult(artwork=ART, **portrait),
        stats=c.Stats(festive_spirit=90, sleigh_speed=70, gift_wrapping=50, snowball_accuracy=60,
                      special_ability="Tinsel Toss"),
        lore=c.Lore(card_title="The Navigator", origin_story="Born in a snow globe.", catchphrase="Onward!"),
    )


def test_trading_card_join_and_portrait_fallback():
    assert _card().portrait.status == "generated"
    assert _card(status="fallback", fallback_reason="portrait branch timed out")
    with pytest.raises(ValidationError):
        _card(status="fallback")
    with pytest.raises(ValidationError):
        _card(fallback_reason="unexplained")


def test_stats_are_bounded():
    with pytest.raises(ValidationError):
        c.Stats(festive_spirit=100, sleigh_speed=1, gift_wrapping=1, snowball_accuracy=1, special_ability="x")


# ---- multiverse

def test_invalid_universe_rejected():
    with pytest.raises(ValidationError):
        c.MultiverseBrief(product_id="p1", universe="underwater", style="s", brief="b")


def test_out_of_scope_challenge_rejected():
    with pytest.raises(ValidationError):
        c.ChallengeRequest(creation_id="x", challenge_id="mascot_factory", theme="t", style="s", description="d")
