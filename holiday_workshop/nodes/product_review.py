"""Shared review step for product-reference challenges (Sneaker Lab, Multiverse)."""
from __future__ import annotations

from google.adk import Context

from ..review import Product, reference_part
from ..schemas.contracts import ArtifactReference, CreativeBrief, ProductReview
from ..services import get_services


async def review_artwork(ctx: Context, ref: ArtifactReference, brief: CreativeBrief,
                         product: Product | None, reference=None) -> ProductReview:
    """Loads the exact artifact version and the approved reference, and shows both to the reviewer."""
    generated = await ctx.load_artifact(ref.filename, version=ref.version)
    if generated is None or generated.inline_data is None:
        return ProductReview(status="unable_to_assess", silhouette_fidelity=0, color_accuracy=0,
                             theme_alignment=0, visual_quality=0, issues=["generated image missing"])
    if reference is None and product is not None:
        reference = reference_part(product)
    return await get_services().reviewer.review(
        generated=generated, reference=reference,
        brief=f"{brief.title}: {brief.description}. Style: {brief.visual_style}. "
              f"Palette: {', '.join(brief.color_palette)}",
        product=product,
    )
