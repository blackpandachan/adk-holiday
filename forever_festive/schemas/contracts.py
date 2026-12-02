"""Typed data contracts for the four in-scope challenges.

Scope (Kelby, 2026-12-02): Santa's Sneaker Lab, PUMA Legends: Holiday Edition,
The PUMA Multiverse and The Ugly Sweater Championship. Contracts for the other
kit challenges were dropped; add them back only if those come into scope.

Rules:
- Images never travel through these models as bytes; use ArtifactReference.
- Free text from employees is length-bounded here; content policy lives elsewhere.
- Fictional stats/lore are fantasy attributes, never an assessment of a real person.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ChallengeId = Literal["sneaker_lab", "holiday_legends", "multiverse", "ugly_sweater", "snow_globe",
                      "holiday_comic", "action_figure", "card_pack", "snowball_showdown",
                      "photo_booth", "nice_list"]
AspectRatio = Literal["1:1", "3:4", "4:3", "16:9", "9:16", "2:3", "3:2", "4:5", "5:4"]
# fantasy = medieval winter festival, space = alien planet.
Universe = Literal["gingerbread", "cyberpunk", "fantasy", "space", "arctic_expedition"]

Short = Field(max_length=80)
Desc = Field(max_length=500)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LlmOutput(BaseModel):
    """Base for models used as a Gemini response/output schema.

    extra="forbid" emits additionalProperties:false, which the Gemini API rejects
    (400 'Unknown name "additional_properties"'), so LLM outputs ignore extras instead.
    """

    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _clip_long_strings(cls, data: Any) -> Any:
        """Gemini does not reliably honour maxLength, so clip instead of failing the run."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        for name, field in cls.model_fields.items():
            limit = next((m.max_length for m in field.metadata
                          if getattr(m, "max_length", None) is not None), None)
            value = data.get(name)
            if limit and isinstance(value, str) and len(value) > limit:
                data[name] = value[: limit - 1].rstrip() + "\u2026"
        return data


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


class CreativeBrief(LlmOutput):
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


class ProductReview(LlmOutput):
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
    challenge_id: ChallengeId
    title: str = Short
    description: str = Field(max_length=500)
    artwork: ArtifactReference
    extra_artifacts: list[ArtifactReference] = Field(default_factory=list)
    review_status: Literal["pass", "private_draft", "not_reviewed"] = "not_reviewed"
    image_operations_used: int = Field(ge=0, default=0)
    fictional_label: str = "Fictional internal AI concept. Not a PUMA product."


# ---------------------------------------------------------------- 04 ugly sweater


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


# ---------------------------------------------------------------- 02 holiday legends


class CharacterBrief(LlmOutput):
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


class Stats(LlmOutput):
    """Fantasy card attributes, 1-99. Not a real-person assessment."""

    festive_spirit: int = Field(ge=1, le=99)
    sleigh_speed: int = Field(ge=1, le=99)
    gift_wrapping: int = Field(ge=1, le=99)
    snowball_accuracy: int = Field(ge=1, le=99)
    special_ability: str = Short


class Lore(LlmOutput):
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


# ---------------------------------------------------------------- 03 multiverse


class MultiverseBrief(_Strict):
    product_id: str
    universe: str = Field(max_length=80)  # a key of workflows.multiverse.UNIVERSES or your own idea
    style: str = Short
    brief: str = Desc
