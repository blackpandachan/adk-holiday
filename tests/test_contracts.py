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

# Every contract each workflow spec (planning kit workflows/01-09) proposes.
SPEC_CONTRACTS = {
    "sneaker_lab": ["CreativeBrief", "ArtifactReference", "ProductReview", "CreationResult"],
    "ugly_sweater": ["ConceptSet", "ConceptSelection", "CreativeBrief", "CreationResult"],
    "holiday_legends": ["CharacterBrief", "PortraitResult", "Stats", "Lore", "CreationResult"],
    "mascot_factory": ["MascotBrief", "ArtifactReference", "EditSelection", "CreationResult"],
    "north_pole_games": ["SportBrief", "SportConcept", "EquipmentConcept", "EventBrief", "CreationResult"],
    "multiverse": ["MultiverseBrief", "CreativeBrief", "ArtifactReference", "ProductReview", "CreationResult"],
    "north_pole_pictures": ["MovieConcept", "CreativeBrief", "ArtifactReference", "CreationResult"],
    "time_machine": ["EraBrief", "ProductReference", "StyleGuide", "CreativeBrief", "CreationResult"],
    "holiday_catalog": ["CatalogSelection", "EditorialBrief", "CoverArtifact", "CatalogResult"],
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


def test_edit_selection_rules():
    assert c.EditSelection(action="keep")
    assert c.EditSelection(action="edit", edit_instruction="add a scarf", confirm_extra_credit=True)
    with pytest.raises(ValidationError):
        c.EditSelection(action="edit", edit_instruction="add a scarf")  # no credit confirmation
    with pytest.raises(ValidationError):
        c.EditSelection(action="edit", confirm_extra_credit=True)  # no instruction
    with pytest.raises(ValidationError):
        c.EditSelection(action="keep", confirm_extra_credit=True)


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


# ---- north pole games

def _sport(requires):
    return c.SportConcept(name="Snowshoe Polo", summary="Polo on snowshoes.", requires_equipment=requires)


def test_event_brief_equipment_matches_branch():
    equip = c.EquipmentConcept(name="Candy mallet", description="Peppermint striped.")
    assert c.EventBrief(sport=_sport(True), equipment=equip, rules=["No running"], poster=BRIEF)
    assert c.EventBrief(sport=_sport(False), rules=["No running"], poster=BRIEF)
    with pytest.raises(ValidationError):
        c.EventBrief(sport=_sport(True), rules=["No running"], poster=BRIEF)
    with pytest.raises(ValidationError):
        c.EventBrief(sport=_sport(False), equipment=equip, rules=["No running"], poster=BRIEF)
    with pytest.raises(ValidationError):
        c.EventBrief(sport=_sport(False), rules=["x" * 161], poster=BRIEF)


# ---- multiverse / time machine

def test_invalid_universe_and_era_rejected():
    with pytest.raises(ValidationError):
        c.MultiverseBrief(product_id="p1", universe="underwater", style="s", brief="b")
    with pytest.raises(ValidationError):
        c.EraBrief(product_id="p1", era="1960s", theme="t")


def test_grounded_brief_carries_its_grounding():
    g = c.GroundedCreativeBrief(**BRIEF, product_id="p1", era="1980s")
    assert isinstance(g, c.CreativeBrief) and g.era == "1980s"
    with pytest.raises(ValidationError):
        c.GroundedCreativeBrief(**BRIEF, product_id="p1")


# ---- catalog

def test_catalog_selection_unique_entries():
    with pytest.raises(ValidationError):
        c.CatalogSelection(entry_ids=["a", "a"], editorial_theme="Winter")


def test_catalog_publish_needs_approval():
    base = dict(catalog_id="cat1", headline="Forever Festive", entries=[ART])
    assert c.CatalogResult(**base).status == "pending_approval"
    assert c.CatalogResult(**base, status="published", approved_by_admin=True)
    with pytest.raises(ValidationError):
        c.CatalogResult(**base, status="published")
