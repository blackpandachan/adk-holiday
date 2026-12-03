"""Helpers shared by challenge workflows."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, TypeVar

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm
from google.genai import types
from pydantic import BaseModel, ValidationError

from ..services import get_services

T = TypeVar("T", bound=BaseModel)

# Role -> model. Tests pass scripted fakes; production uses the configured text model.
ModelFor = Callable[[str], "str | BaseLlm"]

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


def default_model_for(role: str) -> str:
    settings = get_services().settings
    return settings.story_model if role == "storyteller" else settings.text_model


def global_instruction() -> str:
    return (PROMPTS / "global.md").read_text()


def make_agent(name: str, *, role: str, instruction: str, output_schema: type[BaseModel],
               model_for: ModelFor, output_key: str | None = None) -> Agent:
    """Single-turn structured agent. Distinct name per workflow instance."""
    return Agent(
        name=name,
        model=model_for(role),
        instruction=global_instruction() + "\n\n" + instruction,
        output_schema=output_schema,
        output_key=output_key,
    )


def parse_form(raw: Any, model: type[T], *, text_field: str = "description",
               defaults: dict[str, Any] | None = None) -> T:
    """Accept the API's JSON form, or plain chat text from `adk web`.

    Raises ValueError with a user-safe message; no LLM is ever used to repair input.
    """
    if isinstance(raw, model):
        return raw
    data: dict[str, Any] = dict(defaults or {})
    if isinstance(raw, types.Content):  # the Runner hands START the user's message
        raw = "".join(p.text or "" for p in (raw.parts or []))
    if isinstance(raw, dict):
        data.update(raw)
        data.pop("photos", None)
    elif isinstance(raw, str):
        text = raw.strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            data.update(parsed)
            data.pop("photos", None)  # slot names of attached images (holiday_workshop/photos.py)
        else:
            data[text_field] = text[:500]
    try:
        return model.model_validate(data)
    except ValidationError as e:
        fields = ", ".join(".".join(str(p) for p in err["loc"]) for err in e.errors())
        raise ValueError(f"Invalid form input ({fields}).") from e


def as_model(value: Any, model: type[T]) -> T:
    """Agents with output_schema may hand back a dict; normalize deterministically."""
    if isinstance(value, model):
        return value
    if isinstance(value, str):
        return model.model_validate_json(value)
    return model.model_validate(value)


UPLOAD_MIME = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
MAX_UPLOAD_BYTES = 7 * 1024 * 1024


def extract_upload(raw: Any) -> types.Part | None:
    """First attached image in the person's message (adk web lets you attach a file)."""
    if not isinstance(raw, types.Content):
        return None
    for part in raw.parts or []:
        blob = part.inline_data
        if blob and blob.data and blob.mime_type in UPLOAD_MIME:
            if len(blob.data) > MAX_UPLOAD_BYTES:
                raise ValueError("The attached image is larger than 7 MB.")
            return part
    return None


def uploaded_product():
    """Stand-in catalog entry when the person brings their own reference photo."""
    from ..review import Product

    return Product(product_id="upload", name="Your product", category="product from your photo",
                   silhouette_notes="match the product in the attached reference photo exactly: "
                                    "shape, proportions, construction details")
