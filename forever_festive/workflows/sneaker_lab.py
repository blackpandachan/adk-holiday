"""01 Santa's Sneaker Lab: reference-conditioned design with a bounded maker-checker cycle.

form -> creative director -> make (image, conditioned on the approved silhouette)
     -> check (Frost sees generated + reference) -> pass: card
                                                -> revise (once, if a credit is left): make
                                                -> otherwise: private draft card
At most 2 paid images per run, disclosed up front.
"""
from __future__ import annotations

from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..nodes.paid_image import generate_artwork
from ..nodes.product_review import review_artwork
from ..render import CardSpec, render_card
from ..review import Product, catalog, reference_part
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief
from ..services import get_services
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "sneaker_lab"
MAX_ATTEMPTS = 2


class SneakerForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = "suede-classic"
    theme: str = Field(default="snowy winter night", max_length=80)
    palette: list[str] = Field(default_factory=lambda: ["deep red", "ivory", "gold"], max_length=5)
    materials: list[str] = Field(default_factory=lambda: ["velvet", "faux fur trim"], max_length=4)
    description: str = Field(default="", max_length=500)

    @field_validator("product_id")
    @classmethod
    def _approved(cls, v: str) -> str:
        if v not in catalog():
            raise ValueError("not an approved product")
        return v


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, SneakerForm)
        except ValueError as e:
            yield Event(message=f"{e} Choose one of: {', '.join(catalog())}. No credits were used.",
                        route="invalid")
            return
        svc = get_services()
        user = ctx.get_invocation_context().user_id
        svc.ledger.ensure_wallet(user, svc.default_image_limit)
        remaining = svc.ledger.wallet(user)["remaining"]
        if remaining < 1:
            yield Event(message="You have no image credits left.", route="invalid")
            return
        max_attempts = min(MAX_ATTEMPTS, remaining)
        product = catalog()[form.product_id]
        yield Event(
            message=(f"Designing on the {product.name} silhouette. This uses 1 image credit, and "
                     f"{'1 more if Frost asks for one revision' if max_attempts > 1 else 'no revision (only 1 credit left)'}."),
            state={"sneaker_form": form.model_dump(), "sneaker_attempt": 0,
                   "sneaker_max_attempts": max_attempts, "sneaker_revision": ""},
        )
        yield Event(output={"form": form.model_dump(), "product": product.model_dump()}, route="ok")

    director = make_agent(
        f"{p}_creative_director", role="creative_director", model_for=model_for,
        output_schema=CreativeBrief, output_key="sneaker_brief",
        instruction=(
            "You are Jingle, creative director of Santa's Sneaker Lab. The user message holds the "
            "employee's form and the approved product. Design ONE fictional holiday colorway of "
            "that exact silhouette: keep its shape and construction (silhouette_notes), apply the "
            "theme, palette and materials. image_prompt: a clean studio product shot of the single "
            "shoe in three-quarter side view on a festive but uncluttered set, matching the "
            "reference silhouette exactly. No text, logos or people. aspect_ratio 4:3."
        ),
    )

    @node(name=f"{p}_make")
    async def make(ctx: Context, node_input: Any):
        brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"])
        product = catalog()[ctx.state["sneaker_form"]["product_id"]]
        attempt = int(ctx.state["sneaker_attempt"]) + 1
        revision = ctx.state.get("sneaker_revision") or ""
        prompt = brief.image_prompt + (f" Revision: {revision}" if revision else "")
        ref_part = reference_part(product)
        art = await generate_artwork(
            ctx, brief.model_copy(update={"image_prompt": prompt[:2000]}), slot="sneaker",
            attempt=attempt, challenge_id=CHALLENGE, references=[ref_part] if ref_part else None,
        )
        yield Event(state={"sneaker_attempt": attempt}, output=art.model_dump())

    @node(name=f"{p}_check")
    async def check(ctx: Context, node_input: Any):
        art = as_model(node_input, ArtifactReference)
        brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"])
        product: Product = catalog()[ctx.state["sneaker_form"]["product_id"]]
        review = await review_artwork(ctx, art, brief, product)
        attempt = int(ctx.state["sneaker_attempt"])
        state = {"sneaker_review": review.model_dump(), "sneaker_artwork": art.model_dump()}
        if review.status == "pass":
            route = "pass"
        elif review.status == "policy_block":
            route = "blocked"
        elif review.status == "revise" and attempt < int(ctx.state["sneaker_max_attempts"]):
            state["sneaker_revision"] = review.revision_prompt
            route = "revise"
        else:
            route = "draft"  # aesthetic miss with no budget left: keep privately, explain
        yield Event(state=state, output=art.model_dump(), route=route)

    def blocked():
        yield Event(message="This design was blocked by the content reviewer and was not saved to "
                            "your collection.")

    @node(name=f"{p}_finish")
    async def finish(ctx: Context, node_input: Any):
        art = ArtifactReference.model_validate(ctx.state["sneaker_artwork"])
        brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"])
        review = ctx.state["sneaker_review"]
        passed = review["status"] == "pass"
        product = catalog()[ctx.state["sneaker_form"]["product_id"]]
        img = await ctx.load_artifact(art.filename, version=art.version)
        png = render_card(img.inline_data.data, CardSpec(
            title=brief.title, subtitle=f"{product.name} - Santa's Sneaker Lab",
            body=brief.description,
            footer="Frost approved" if passed else "Private draft: " + "; ".join(review["issues"])[:55],
        ))
        version = await ctx.save_artifact("card.png", types.Part.from_bytes(data=png, mime_type="image/png"))
        attempts = int(ctx.state["sneaker_attempt"])
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=brief.title,
            description=brief.description,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[art], review_status="pass" if passed else "private_draft",
            image_operations_used=attempts,
        )
        yield Event(message=f"'{brief.title}' is ready after {attempts} image(s)"
                            + ("." if passed else ", saved as a private draft."))
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": director}),
            (director, make, check),
            (check, {"pass": finish, "draft": finish, "revise": make, "blocked": blocked}),
        ],
    )
