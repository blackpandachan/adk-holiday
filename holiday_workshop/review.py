"""Multimodal product review (Frost) and the approved product catalog.

The reviewer must SEE the images: it receives the generated image bytes and the
approved reference bytes as image parts, never filenames. Scores are heuristic,
not brand certification. Without a reference image it reports unable_to_assess.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from google.genai import types
from pydantic import BaseModel

from .schemas.contracts import ProductReview

CATALOG_FILE = Path(__file__).resolve().parent / "catalog" / "products.json"
# Reference packshots ship in the repo, so a fresh clone has them. FESTIVE_CATALOG_DIR overrides.
CATALOG_IMAGES = CATALOG_FILE.parent / "images"


class Product(BaseModel):
    product_id: str
    name: str
    category: str
    silhouette_notes: str
    reference_file: str | None = None
    culture: str | None = None        # the sport or street culture directors build scenes from
    colorway: str | None = None       # as sold on puma.com; workflows restyle it
    style_number: str | None = None
    source_url: str | None = None


@lru_cache
def catalog() -> dict[str, Product]:
    data = json.loads(CATALOG_FILE.read_text())
    return {p["product_id"]: Product(**p) for p in data["products"]}


async def resolve_reference(ctx, upload_state_key: str, product: Product) -> types.Part | None:
    """The person's uploaded photo if they attached one, else the approved catalog image."""
    upload = ctx.state.get(upload_state_key)
    if upload:
        part = await ctx.load_artifact(upload["filename"], version=upload["version"])
        if part is not None:
            return part
    return reference_part(product)


def catalog_image(product: Product) -> Path | None:
    if not product.reference_file:
        return None
    root = Path(os.environ.get("FESTIVE_CATALOG_DIR") or CATALOG_IMAGES).resolve()
    path = (root / product.reference_file).resolve()
    return path if root in path.parents and path.is_file() else None


def reference_part(product: Product) -> types.Part | None:
    """The product's reference image, by allowlisted catalog name only.

    Looks in FESTIVE_CATALOG_DIR when it is set, else in the bundled catalog/images folder.
    """
    path = catalog_image(product)
    if path is None:
        return None
    mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return types.Part.from_bytes(data=path.read_bytes(), mime_type=mime)


class Reviewer(Protocol):
    async def review(self, *, generated: types.Part, reference: types.Part | None,
                     brief: str, product: Product | None) -> ProductReview: ...


REVIEW_INSTRUCTION = """You are Frost, the quality reviewer for fictional internal holiday concepts.
Image 1 is the GENERATED concept. Image 2, if present, is the APPROVED product reference.
Score 0-1: silhouette_fidelity (shape vs reference), color_accuracy (vs the brief),
theme_alignment (vs the brief), visual_quality. Image 2 sets the SHAPE only: the concept is
meant to remake the product's colours, materials and textures for the brief (gingerbread, chrome,
knit, candy cane...), so judge colour against the brief, never against the reference colourway,
and never list a reinterpreted material or colour as an issue. status: "pass" if it is good enough to show,
"revise" with a short revision_prompt if one focused fix would clearly help, "policy_block" only
for unsafe or inappropriate content, "unable_to_assess" if an image is missing or unreadable.
Captions, watermarks, garbled or misspelled lettering, numbers, and any other company's logo
or symbol in image 1 are issues: return "revise" with a revision_prompt asking to remove them
(text is rendered separately later). This is an internal PUMA project, so PUMA's own marks on a
PUMA product (the side stripe, a clean PUMA wordmark or cat on the shoe) are NOT issues.
List concrete issues. Scores are heuristic; never claim brand compliance.
Brief: {brief}
Product: {product}"""


@dataclass
class GeminiReviewer:
    model: str
    client: object | None = None

    async def review(self, *, generated, reference, brief, product):
        from google import genai

        client = self.client or genai.Client()
        contents: list = [generated]
        if reference is not None:
            contents.append(reference)
        contents.append(REVIEW_INSTRUCTION.format(
            brief=brief[:1500],
            product=(f"{product.name}: {product.silhouette_notes}" if product else "none"),
        ))
        resp = await client.aio.models.generate_content(
            model=self.model, contents=contents,
            config=types.GenerateContentConfig(response_mime_type="application/json",
                                               response_schema=ProductReview, temperature=0.2),
        )
        review = ProductReview.model_validate_json(resp.text)
        if reference is None and product is not None and review.status == "pass":
            review.issues.append("No approved reference image available; silhouette not verified.")
        return review


@dataclass
class FakeReviewer:
    """Scripted verdicts for tests; records what it was shown."""

    verdicts: list[ProductReview] = field(default_factory=list)
    seen: list[dict] = field(default_factory=list)

    async def review(self, *, generated, reference, brief, product):
        self.seen.append(dict(generated_bytes=len(generated.inline_data.data),
                              has_reference=reference is not None, brief=brief))
        if self.verdicts:
            return self.verdicts.pop(0)
        return ProductReview(status="pass", silhouette_fidelity=0.9, color_accuracy=0.9,
                             theme_alignment=0.9, visual_quality=0.9)
