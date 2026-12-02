"""Typed data contracts for every challenge workflow.

Covers all contracts named in the workflow specs (workflows/01-09). The original
planning kit's examples/contracts.py defined only the shared subset.

Rules:
- Images never travel through these models as bytes; use ArtifactReference.
- Free text from employees is length-bounded here; content policy lives elsewhere.
- Fictional stats/lore are fantasy attributes, never an assessment of a real person.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ChallengeId = Literal[
    "sneaker_lab",
    "ugly_sweater",
    "holiday_legends",
    "mascot_factory",
    "north_pole_games",
    "multiverse",
    "north_pole_pictures",
    "time_machine",
]
AdminChallengeId = Literal["holiday_catalog"]
AspectRatio = Literal["1:1", "3:4", "4:3", "16:9", "9:16", "2:3", "3:2", "4:5", "5:4"]
Universe = Literal["gingerbread", "cyberpunk", "fantasy", "space", "arctic_expedition"]
Era = Literal["1970s", "1980s", "1990s", "2000s", "2150"]

Short = Field(max_length=80)
Desc = Field(max_length=500)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- shared


class ChallengeRequest(_Strict):
    """What the API hands the root workflow after server-side validation."""

    creation_id: str
    challenge_id: ChallengeId
    theme: str = Short
    style: str = Short
    description: str = Desc
    product_id: str | None = None
    # Challenge-specific form fields, validated per challenge before entering the graph.
    fields: dict[str, str] = Field(default_factory=dict)


class CreativeBrief(_Strict):
    title: str = Field(max_length=80)
    description: str = Field(max_length=350)
    image_prompt: str = Field(max_length=2000)
    color_palette: list[str] = Field(max_length=8)
    visual_style: str = Field(max_length=120)
    aspect_ratio: AspectRatio = "1:1"


class ArtifactReference(_Strict):
    filename: str
    version: int = Field(ge=0)
    mime_type: str


class ProductReview(_Strict):
    status: Literal["pass", "revise", "policy_block", "unable_to_assess"]
    silhouette_fidelity: float = Field(ge=0, le=1)
    color_accuracy: float = Field(ge=0, le=1)
    theme_alignment: float = Field(ge=0, le=1)
    visual_quality: float = Field(ge=0, le=1)
    issues: list[str] = Field(default_factory=list, max_length=10)
    revision_prompt: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _revise_needs_prompt(self) -> ProductReview:
        # The router decides whether a revision is allowed; this only guarantees
        # that a "revise" verdict is actionable if it is.
        if self.status == "revise" and not self.revision_prompt.strip():
            raise ValueError("a 'revise' review needs a revision_prompt")
        return self


class CreationResult(_Strict):
    creation_id: str
    challenge_id: ChallengeId | AdminChallengeId
    title: str = Short
    description: str = Field(max_length=500)
    artwork: ArtifactReference
    extra_artifacts: list[ArtifactReference] = Field(default_factory=list)
    review_status: Literal["pass", "private_draft", "not_reviewed"] = "not_reviewed"
    image_operations_used: int = Field(ge=0, default=0)
    fictional_label: str = "Fictional internal AI concept. Not a PUMA product."


# ---------------------------------------------------------------- 02 ugly sweater


class Concept(_Strict):
    concept_id: str = Field(pattern=r"^[a-z0-9_-]{1,32}$")
    title: str = Short
    description: str = Field(max_length=300)


class ConceptSet(_Strict):
    concepts: list[Concept] = Field(min_length=3, max_length=3)


class ConceptSelection(_Strict):
    """RequestInput reply. Membership in the persisted ConceptSet is checked by the
    resume handler, which owns the pending approval record."""

    concept_id: str | None = None
    cancel: bool = False

    @model_validator(mode="after")
    def _exactly_one(self) -> ConceptSelection:
        if self.cancel == (self.concept_id is not None):
            raise ValueError("reply must either select a concept_id or cancel, not both or neither")
        return self

    def is_allowed(self, options: ConceptSet) -> bool:
        return self.cancel or self.concept_id in {c.concept_id for c in options.concepts}


# ---------------------------------------------------------------- 03 holiday legends


class CharacterBrief(_Strict):
    display_name: str = Field(max_length=40)
    archetype: str = Short
    traits: list[str] = Field(min_length=1, max_length=5)
    appearance: str = Field(max_length=400)
    signature_move: str = Short


class PortraitResult(_Strict):
    artwork: ArtifactReference
    used_portrait_upload: bool = False  # off until privacy approval (D09)
    # "fallback" = controlled synthetic/placeholder art after a branch failure.
    # A failed branch never silently regenerates (workflows/03).
    status: Literal["generated", "fallback"] = "generated"
    fallback_reason: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _fallback_explained(self) -> PortraitResult:
        if (self.status == "fallback") != bool(self.fallback_reason):
            raise ValueError("fallback_reason is required for, and only for, a fallback portrait")
        return self


class Stats(_Strict):
    """Fantasy card attributes, 1-99. Not a real-person assessment."""

    festive_spirit: int = Field(ge=1, le=99)
    sleigh_speed: int = Field(ge=1, le=99)
    gift_wrapping: int = Field(ge=1, le=99)
    snowball_accuracy: int = Field(ge=1, le=99)
    special_ability: str = Short


class Lore(_Strict):
    card_title: str = Short
    origin_story: str = Field(max_length=400)
    catchphrase: str = Short


class TradingCardContent(_Strict):
    """Output of the deterministic normalize node after the JoinNode; the Pillow
    renderer consumes this, so the join's raw SDK shape never reaches it."""

    character: CharacterBrief
    portrait: PortraitResult
    stats: Stats
    lore: Lore


# ---------------------------------------------------------------- 04 mascot factory


class MascotBrief(_Strict):
    name: str = Field(max_length=40)
    species: str = Short
    personality: str = Field(max_length=200)
    outfit: str = Field(max_length=200)
    ability: str = Short
    image_prompt: str = Field(max_length=2000)


class EditSelection(_Strict):
    """RequestInput reply. The exact v0 version to load lives in the pending approval
    record, not here, so a client cannot point the edit at another version."""

    action: Literal["keep", "edit"]
    edit_instruction: str = Field(default="", max_length=300)
    confirm_extra_credit: bool = False

    @model_validator(mode="after")
    def _edit_rules(self) -> EditSelection:
        if self.action == "edit":
            if not self.edit_instruction.strip():
                raise ValueError("an edit needs an edit_instruction")
            if not self.confirm_extra_credit:
                raise ValueError("an edit needs explicit extra credit confirmation")
        elif self.edit_instruction or self.confirm_extra_credit:
            raise ValueError("'keep' must not carry an edit instruction or credit confirmation")
        return self


# ---------------------------------------------------------------- 05 north pole games


class SportBrief(_Strict):
    category: str = Short
    absurdity: int = Field(ge=1, le=5)
    setting: str = Short
    equipment_hint: str | None = Field(default=None, max_length=80)


class SportConcept(_Strict):
    name: str = Short
    summary: str = Field(max_length=300)
    requires_equipment: bool


class EquipmentConcept(_Strict):
    name: str = Short
    description: str = Field(max_length=300)


class EventBrief(_Strict):
    sport: SportConcept
    equipment: EquipmentConcept | None = None
    rules: list[str] = Field(min_length=1, max_length=6)
    poster: CreativeBrief

    @model_validator(mode="after")
    def _consistent(self) -> EventBrief:
        if self.sport.requires_equipment != (self.equipment is not None):
            raise ValueError("equipment must be present exactly when the sport requires it")
        if any(len(r) > 160 or not r.strip() for r in self.rules):
            raise ValueError("each rule must be non-empty and at most 160 characters")
        return self


# ---------------------------------------------------------------- 06 multiverse


class MultiverseBrief(_Strict):
    product_id: str
    universe: Universe
    style: str = Short
    brief: str = Desc


# ---------------------------------------------------------------- 07 north pole pictures


class MovieConcept(_Strict):
    title: str = Short
    tagline: str = Short
    genre: str = Short
    synopsis: str = Field(max_length=500)
    protagonist: str = Short


# ---------------------------------------------------------------- 08 time machine


class EraBrief(_Strict):
    product_id: str
    era: Era
    theme: str = Short


class ProductReference(_Strict):
    product_id: str
    name: str
    category: str
    silhouette_notes: str
    reference_artifact: str | None = None  # approved catalog file, never a URL


class StyleGuide(_Strict):
    era: Era
    palette: list[str]
    typography_notes: str
    photography_notes: str


class GroundedCreativeBrief(CreativeBrief):
    """Research Agent output. Echoes what it grounded on so the app can check both IDs
    against the tool calls actually observed before any image dispatch."""

    product_id: str
    era: Era


# ---------------------------------------------------------------- 09 catalog (admin)


class CatalogSelection(_Strict):
    """Admin input. Approval, consent and moderation are rechecked by the app."""

    entry_ids: list[str] = Field(min_length=1, max_length=50)
    editorial_theme: str = Short
    include_cover: bool = True  # cover is optional and uses the separate admin allowance

    @model_validator(mode="after")
    def _unique(self) -> CatalogSelection:
        if len(self.entry_ids) != len(set(self.entry_ids)):
            raise ValueError("duplicate entry_ids in catalog selection")
        return self


class EditorialBrief(_Strict):
    headline: str = Short
    sections: list[str] = Field(max_length=10)
    intro_copy: str = Field(max_length=800)
    cover_prompt: str = Field(max_length=2000)


class CoverArtifact(_Strict):
    artwork: ArtifactReference


class CatalogResult(_Strict):
    catalog_id: str
    headline: str
    entries: list[ArtifactReference]
    cover: ArtifactReference | None = None
    approved_by_admin: bool = False
    status: Literal["pending_approval", "published", "rejected"] = "pending_approval"

    @model_validator(mode="after")
    def _publish_needs_approval(self) -> CatalogResult:
        if self.status == "published" and not self.approved_by_admin:
            raise ValueError("a catalog cannot be published without admin approval")
        return self
