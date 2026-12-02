"""03 The PUMA Multiverse: deterministic routing by universe, product image edit, fidelity review.

form (validated product + universe) -> route -> that universe's director (exactly one)
     -> make (edit of the approved product reference) -> Frost fidelity review -> card

One image credit. A non-pass review keeps the result as a private draft (no silent regeneration).
"""
from __future__ import annotations

from typing import Any, get_args

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..nodes.paid_image import generate_artwork
from ..nodes.product_review import review_artwork
from ..render import CardSpec, render_card
from ..review import catalog, reference_part
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief, Universe
from .common import ModelFor, default_model_for, make_agent, parse_form

CHALLENGE = "multiverse"

UNIVERSES: dict[str, str] = {
    "gingerbread": "a gingerbread kingdom: frosted cookie architecture, candy-cane lamps, icing snow",
    "cyberpunk": "a cyberpunk Christmas: neon-lit rainy megacity, holographic garlands, chrome and magenta",
    "fantasy": "a medieval winter festival: torch-lit market square, banners, snowy castle walls",
    "space": "an alien planet holiday: twin moons, crystal ice flora, a glowing nebula sky",
    "arctic_expedition": "an arctic expedition: polar base camp, aurora borealis, sled tracks in deep snow",
}
assert set(UNIVERSES) == set(get_args(Universe)), "universe list must match the contract"


class MultiverseForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = "rs-x"
    universe: Universe = "gingerbread"
    style: str = Field(default="cinematic campaign photo", max_length=80)
    brief: str = Field(default="", max_length=500)

    @field_validator("product_id")
    @classmethod
    def _approved(cls, v: str) -> str:
        if v not in catalog():
            raise ValueError("not an approved product")
        return v


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    def intake(node_input: Any):
        # Validate BEFORE routing: an unmatched route would end the run silently (spike finding).
        try:
            form = parse_form(node_input, MultiverseForm, text_field="brief")
        except ValueError as e:
            yield Event(message=(f"{e} Products: {', '.join(catalog())}. Universes: "
                                 f"{', '.join(UNIVERSES)}. No credits were used."), route="invalid")
            return
        product = catalog()[form.product_id]
        yield Event(
            message=f"Sending the {product.name} to {form.universe.replace('_', ' ')}. This uses 1 image credit.",
            state={"multiverse_form": form.model_dump()},
        )
        yield Event(output={"form": form.model_dump(), "product": product.model_dump()},
                    route=form.universe)

    directors = {
        universe: make_agent(
            f"{p}_director_{universe}", role="creative_director", model_for=model_for,
            output_schema=CreativeBrief, output_key="multiverse_brief",
            instruction=(
                f"You are the Multiverse Agency director for {setting}. The user message holds the "
                "employee's brief and the approved product. Write ONE campaign hero concept that places "
                "that exact product in this universe. image_prompt: edit the provided reference photo of "
                "the product: keep the product's shape, proportions and construction exactly "
                "(silhouette_notes), and place it as the hero in the scene, matching the style. "
                "No text, logos or people. aspect_ratio 16:9."
            ),
        )
        for universe, setting in UNIVERSES.items()
    }

    @node(name=f"{p}_make")
    async def make(ctx: Context, node_input: Any):
        brief = CreativeBrief.model_validate(ctx.state["multiverse_brief"])
        product = catalog()[ctx.state["multiverse_form"]["product_id"]]
        ref = reference_part(product)
        art = await generate_artwork(ctx, brief, slot="hero", challenge_id=CHALLENGE,
                                     references=[ref] if ref else None)
        review = await review_artwork(ctx, art, brief, product)
        if review.status == "policy_block":
            yield Event(message="This image was blocked by the content reviewer and was not saved "
                                "to your collection.")
            return
        passed = review.status == "pass"
        img = await ctx.load_artifact(art.filename, version=art.version)
        png = render_card(img.inline_data.data, CardSpec(
            title=brief.title,
            subtitle=f"{product.name} x {ctx.state['multiverse_form']['universe'].replace('_', ' ')}",
            body=brief.description,
            footer=(f"Fidelity {review.silhouette_fidelity:.0%}" if passed
                    else "Private draft: " + "; ".join(review.issues)[:55]),
        ), width=1024)
        version = await ctx.save_artifact("card.png", types.Part.from_bytes(data=png, mime_type="image/png"))
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=brief.title,
            description=brief.description,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[art], review_status="pass" if passed else "private_draft",
            image_operations_used=1,
        )
        yield Event(state={"multiverse_review": review.model_dump()},
                    message=f"'{brief.title}' is ready" + ("." if passed else ", saved as a private draft."))
        yield Event(output=result.model_dump())

    edges = [("START", intake), (intake, directors)]  # "invalid" has no edge
    edges += [(d, make) for d in directors.values()]
    return Workflow(name=name, edges=edges)
