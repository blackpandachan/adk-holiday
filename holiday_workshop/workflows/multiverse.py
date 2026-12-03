"""The PUMA Multiverse: deterministic routing across 12 universes, product image edit, fidelity review.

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

from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..motion import push_in_gif
from ..outputs import save_motion, describe_saved, save_output
from ..nodes.product_review import review_artwork
from ..render import ICE, CardSpec, render_card
from ..review import Product, catalog, resolve_reference
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief
from ..styles import SURPRISE, rng_for
from ..art_direction import WIDE_FRAMING, culture_for, director_rules
from ..photos import PLACE, PRODUCT, extract_photos, load_references, save_photos, state_key
from .common import ModelFor, default_model_for, make_agent, parse_form, uploaded_product



def _product(state) -> Product:
    pid = state["multiverse_form"]["product_id"]
    return uploaded_product() if pid == "upload" else catalog()[pid]

CHALLENGE = "multiverse"
# Your product, and optionally your own place rebuilt in the chosen universe.
PHOTO_SLOTS = [PRODUCT, PLACE]

UNIVERSES: dict[str, str] = {
    "gingerbread": "a gingerbread kingdom: frosted cookie architecture, candy-cane lamps, icing snow",
    "cyberpunk": "a cyberpunk Christmas: neon-lit rainy megacity, holographic garlands, chrome and magenta",
    "fantasy": "a medieval winter festival: torch-lit market square, banners, snowy castle walls",
    "space": "an alien planet holiday: twin moons, crystal ice flora, a glowing nebula sky",
    "arctic_expedition": "an arctic expedition: polar base camp, aurora borealis, sled tracks in deep snow",
    "toy_workshop": "inside Santa's toy workshop at toy scale: wooden trains, ribbon spools, giant elf hands",
    "snow_globe": "inside a snow globe village: curved glass, slow swirling flakes, tiny lit cottages",
    "lunar_new_year": "a Lunar New Year night market: red lanterns, dragon dance, fireworks overhead",
    "underwater": "an underwater holiday reef: coral decorated like trees, bioluminescent fairy lights",
    "retro_game": "a 16-bit retro video game level: pixel snow, platform blocks, a boss made of tinsel",
    "candy_factory": "a candy factory: chocolate rivers, peppermint pipes, conveyor belts of sweets",
    "art_deco_new_year": "a 1920s art deco New Year's Eve ballroom: gold geometry, champagne towers",
}


class MultiverseForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str | None = None  # None: your attached photo, or the default product
    universe: str = Field(default=SURPRISE, max_length=40)

    @field_validator("universe")
    @classmethod
    def _known_universe(cls, v: str) -> str:
        # Routing needs a known key: an unmatched route would end the run silently.
        v = v.strip().lower().replace(" ", "_").replace("-", "_")
        if v != SURPRISE and v not in UNIVERSES:
            raise ValueError("unknown universe")
        return v
    style: str = Field(default="cinematic campaign photo", max_length=80)
    brief: str = Field(default="", max_length=500)

    @field_validator("product_id")
    @classmethod
    def _approved(cls, v: str | None) -> str | None:
        if v is not None and v not in catalog():
            raise ValueError("not an approved product")
        return v


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        # Validate BEFORE routing: an unmatched route would end the run silently (spike finding).
        try:
            form = parse_form(node_input, MultiverseForm, text_field="brief")
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=(f"{e} Products: {', '.join(catalog())}. Universes: "
                                 f"{', '.join(UNIVERSES)}. Nothing was spent."), route="invalid")
            return
        state = {}
        if photos:
            state[state_key(CHALLENGE)] = saved = await save_photos(ctx, CHALLENGE, photos)
        if "product" in photos and form.product_id is None:
            state["multiverse_upload"] = saved["product"]
            form = form.model_copy(update={"product_id": "upload"})
        elif form.product_id is None:  # Surprise me: any catalog product, seeded per run
            form = form.model_copy(update={
                "product_id": rng_for(ctx.session.id, "multiverse-product").choice(sorted(catalog()))})
        if form.universe == SURPRISE:
            form = form.model_copy(update={
                "universe": rng_for(ctx.session.id, "multiverse").choice(sorted(UNIVERSES))})
        product = _product({"multiverse_form": form.model_dump()})
        yield Event(
            message=(f"Sending {product.name} to {form.universe.replace('_', ' ')}"
                     + (", built over your place" if "place" in photos else "")
                     + ". Making 1 image (about 3 cents)."),
            state={**state, "multiverse_form": form.model_dump()},
        )
        yield Event(output={"form": form.model_dump(), "product": product.model_dump(),
                            "culture_direction": culture_for(product.product_id),
                            "has_photo_place": "place" in photos},
                    route=form.universe)

    directors = {
        universe: make_agent(
            f"{p}_director_{universe}", role="creative_director", model_for=model_for,
            output_schema=CreativeBrief, output_key="multiverse_brief",
            instruction=(
                f"You are the Multiverse Agency director for {setting}. The user message holds the "
                "employee's brief and the approved product. Write ONE PUMA holiday campaign key "
                "visual that drops that exact product into this universe as if a sports brand had "
                "built a stadium, track or arena there: blend the universe with the product's own "
                "sport culture (culture_direction). Restyle the shoe's materials to belong to the "
                "universe while its shape, proportions and construction stay exactly as in the "
                "reference (silhouette_notes). Title: two to four punchy words. image_prompt: "
                "the shoe is the hero, large in frame, no people. If has_photo_place is true, a "
                "photo of a real place is attached: rebuild that place (its layout and landmarks "
                "stay recognisable) in this universe's materials, with the product in it. "
                "aspect_ratio 16:9."
                + director_rules(WIDE_FRAMING)
            ),
        )
        for universe, setting in UNIVERSES.items()
    }

    @node(name=f"{p}_make")
    async def make(ctx: Context, node_input: Any):
        brief = CreativeBrief.model_validate(ctx.state["multiverse_brief"])
        product = _product(ctx.state)
        ref = await resolve_reference(ctx, "multiverse_upload", product)
        refs = await load_references(ctx, CHALLENGE, [PLACE])
        if ref is not None:
            refs.parts.insert(0, ref)
            refs.labels.insert(0, PRODUCT.prompt_label)
        try:
            art = await generate_artwork(ctx, brief, slot="hero", challenge_id=CHALLENGE,
                                         references=refs)
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        review = await review_artwork(ctx, art, brief, product, ref)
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
                    else "Private draft: " + "; ".join(review.issues)),  # the card clips with an ellipsis
            frame=ICE, kicker="Multiverse",
        ))
        card = await save_output(ctx, CHALLENGE, "card.png", png, "image/png")
        hero_bytes = img.inline_data.data
        motion = await save_motion(ctx, CHALLENGE, "push-in.gif", lambda: push_in_gif(hero_bytes))
        version = card.version
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=brief.title,
            description=brief.description,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[*motion, art], review_status="pass" if passed else "private_draft",
            image_operations_used=1,
        )
        yield Event(state={"multiverse_review": review.model_dump()},
                    message=f"'{brief.title}' is ready" + ("." if passed else ", saved as a private draft.")
                            + f"\nSaved to {describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    edges = [("START", intake), (intake, directors)]  # "invalid" has no edge
    edges += [(d, make) for d in directors.values()]
    return Workflow(name=name, edges=edges)
