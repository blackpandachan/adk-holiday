from typing import Literal
from pydantic import BaseModel, Field

ChallengeId = Literal['sneaker_lab','ugly_sweater','holiday_legends','mascot_factory','north_pole_games','multiverse','north_pole_pictures','time_machine']

class ChallengeRequest(BaseModel):
    challenge_id: ChallengeId
    theme: str = Field(max_length=80)
    style: str = Field(max_length=80)
    description: str = Field(max_length=500)
    product_id: str | None = None
    reference_artifact: str | None = None

class CreativeBrief(BaseModel):
    title: str = Field(max_length=80)
    description: str = Field(max_length=350)
    image_prompt: str
    color_palette: list[str]
    visual_style: str
    aspect_ratio: Literal['1:1','3:4','4:3','16:9']

class ArtifactReference(BaseModel):
    filename: str
    version: int = Field(ge=0)
    mime_type: str

class ProductReview(BaseModel):
    status: Literal['pass','revise','policy_block','unable_to_assess']
    silhouette_fidelity: float = Field(ge=0,le=1)
    color_accuracy: float = Field(ge=0,le=1)
    theme_alignment: float = Field(ge=0,le=1)
    visual_quality: float = Field(ge=0,le=1)
    issues: list[str]
    revision_prompt: str = ''

class Concept(BaseModel):
    concept_id: str
    title: str
    description: str

class ConceptSet(BaseModel):
    concepts: list[Concept] = Field(min_length=3,max_length=3)

class ConceptSelection(BaseModel):
    concept_id: str | None = None
    cancel: bool = False

class CreationResult(BaseModel):
    creation_id: str
    challenge_id: ChallengeId
    title: str
    description: str
    artwork: ArtifactReference
    review_status: Literal['pass','private_draft','not_reviewed']
