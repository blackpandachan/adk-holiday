"""Snow Globe Maker: your favorite product (or anything you photograph) inside a snow globe.

form -> (scene designer | plaque poet) -> join -> globe image (product reference) -> card

One image on the Lite model. Shows parallel agents feeding one image step, and a
reference image (catalog product or your own photo) carried into the generation.
"""
from __future__ import annotations

import json
import re
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..motion import shake_gif
from ..outputs import save_motion, describe_saved, save_output
from ..render import GOLD, CardSpec, render_card
from ..review import Product, catalog, reference_part
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief, LlmOutput
from ..styles import SEASONS, SURPRISE, pick, rng_for
from ..art_direction import CARD_FRAMING, director_rules
from ..photos import FIGURINES, PLACE, PRODUCT, extract_photos, has, load_references, save_photos, state_key
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form, uploaded_product

CHALLENGE = "snow_globe"
# Multi-image composition: a product, your people or pets as figurines, your place as the diorama.
PHOTO_SLOTS = [PRODUCT, FIGURINES, PLACE]

SCENES = {
    "office": "a tiny version of a cosy office with desks, a coffee machine and a holiday party",
    "mountain lodge": "a miniature alpine lodge with a ski slope and a chairlift",
    "city street": "a miniature city street with shop windows, tram lines and string lights",
    "north pole": "Santa's workshop village with elves, reindeer stables and a candy-cane pole",
    "stadium": "a miniature snowy football stadium under floodlights",
    "forest": "a moonlit pine forest with a frozen pond and a tiny campfire",
    "beach": "a palm-tree beach holiday with sand snow and a sun in a Santa hat",
}
BASES = ["carved walnut wood", "polished brass with engraving", "red lacquer with gold trim",
         "glittery white porcelain", "a stack of tiny wrapped presents", "mossy stone"]


class GlobeForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str | None = None  # None: your attached photo, or a surprise product
    scene: str = Field(default=SURPRISE, max_length=120)  # a scene key or your own idea
    season: str = Field(default=SURPRISE, max_length=80)
    who: str = Field(default="", max_length=120)  # optional: who else is in the globe
    dedication: str = Field(default="", max_length=60)  # e.g. "For the Finance team"
    description: str = Field(default="", max_length=500)

    @field_validator("product_id")
    @classmethod
    def _approved(cls, v: str | None) -> str | None:
        if v is not None and v not in catalog():
            raise ValueError("not a known product")
        return v


class Plaque(LlmOutput):
    title: str = Field(max_length=40)
    rhyme: str = Field(max_length=200)


def plaque_lines(rhyme: str) -> str:
    """Verse lines joined with ' / '. Models sometimes join lines with ', ' instead of newlines."""
    lines = [ln.strip() for ln in rhyme.splitlines() if ln.strip()]
    if len(lines) == 1:
        lines = [ln.strip() for ln in re.split(r"[,;]\s+(?=[A-Z])", lines[0])]
    return " / ".join(lines)


def _product(state) -> Product:
    pid = state["globe_form"]["product_id"]
    return uploaded_product() if pid == "upload" else catalog()[pid]


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, GlobeForm)
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Products: {', '.join(catalog())}. Nothing was spent.",
                        route="invalid")
            return
        rnd = rng_for(ctx.session.id, "globe")
        state: dict[str, Any] = {}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        if "product" in photos and form.product_id is None:
            pid = "upload"
        else:
            pid = form.product_id or rnd.choice(sorted(catalog()))
        form = form.model_copy(update={"product_id": pid, "scene": pick(form.scene, SCENES, rnd),
                                       "season": pick(form.season, SEASONS, rnd)})
        state["globe_form"] = form.model_dump()
        state["globe_base"] = rnd.choice(BASES)
        product = _product(state)
        scene = "your place" if "place" in photos else form.scene
        figs = " with your figurines" if "figurines" in photos else ""
        yield Event(message=f"Building a {form.season} snow globe: {product.name} in "
                            f"{scene}{figs}. Making 1 image (about 3 cents).", state=state)
        yield Event(route="ok", output=json.dumps({
            **form.model_dump(), "product": product.model_dump(),
            "has_photo_figurines": "figurines" in photos, "has_photo_place": "place" in photos,
            "scene_detail": SCENES.get(form.scene, form.scene),
            "season_detail": SEASONS.get(form.season, form.season),
            "base": state["globe_base"],
        }))

    designer = make_agent(
        f"{p}_scene_designer", role="art_director", model_for=model_for,
        output_schema=CreativeBrief, output_key="globe_brief",
        instruction=(
            "You are Stitch, the miniature-set designer for a PUMA holiday campaign. The user "
            "message describes a snow globe. Write an image brief for a product photo of a glass "
            "snow globe on its base (the 'base' material): inside, the product stands as the "
            "oversized hero on a tiny diorama of scene_detail with season_detail touches, plus "
            "anyone named in 'who' as tiny figurines mid-celebration. Make it graphic, not cosy: "
            "the globe sits on a glossy surface against a seamless backdrop of one saturated colour, "
            "lit by a hard key light with a bright rim on the glass, snow swirling as if just "
            "shaken, the scene inside lit like a tiny floodlit stadium. Keep the product's exact "
            "shape (silhouette_notes). If has_photo_figurines is true, the figurines are modelled on "
            "an attached photo: describe their poses and festive accessories, never their bodies. "
            "If has_photo_place is true, the diorama is a miniature of the photographed place "
            "instead of scene_detail. aspect_ratio 4:5."
            + director_rules(CARD_FRAMING)
        ),
    )
    poet = make_agent(
        f"{p}_plaque_poet", role="copywriter", model_for=model_for, output_schema=Plaque,
        instruction=(
            "You are Tinsel, the plaque engraver. For the snow globe in the user message, write a "
            "short title for the brass plaque and a warm, funny four-line rhyme (AABB) about the "
            "scene, one line per verse line separated by newlines. Include the dedication if one is given. Keep it kind and inclusive."
        ),
    )
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_make")
    async def make(ctx: Context, node_input: dict[str, Any]):
        brief = as_model(node_input[f"{p}_scene_designer"], CreativeBrief)
        plaque = as_model(node_input[f"{p}_plaque_poet"], Plaque)
        product = _product(ctx.state)
        if product.product_id == "upload":
            refs = await load_references(ctx, CHALLENGE, PHOTO_SLOTS)
        else:  # a catalog product: its approved image (if configured) replaces the product photo
            refs = await load_references(ctx, CHALLENGE, [FIGURINES, PLACE])
            catalog_ref = reference_part(product)
            if catalog_ref is not None:
                refs.parts.insert(0, catalog_ref)
                refs.labels.insert(0, PRODUCT.prompt_label)
        if refs:
            brief = brief.model_copy(update={"image_prompt": (
                brief.image_prompt + " The globe is composed from the attached images as "
                "labelled: the product inside as the hero"
                + (", the figurines around it" if has(ctx.state, CHALLENGE, "figurines") else "")
                + (", the diorama built as a miniature of the place" if has(ctx.state, CHALLENGE, "place") else "")
                + ".")[:2000]})
        try:
            art = await generate_artwork(ctx, brief, slot="globe", challenge_id=CHALLENGE,
                                         references=refs)
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        img = await ctx.load_artifact(art.filename, version=art.version)
        form = ctx.state["globe_form"]
        png = render_card(img.inline_data.data, CardSpec(
            title=plaque.title, subtitle=form.get("dedication") or f"{product.name} - {form['season'].title()}",
            body=plaque_lines(plaque.rhyme), footer="Shake gently. Contents: 100% festive.",
            frame=GOLD, kicker="Snow Globe",
        ))
        card = await save_output(ctx, CHALLENGE, "card.png", png, "image/png")
        globe_bytes = img.inline_data.data
        motion = await save_motion(ctx, CHALLENGE, "shake.gif", lambda: shake_gif(globe_bytes))
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=plaque.title,
            description=plaque.rhyme, artwork=card, extra_artifacts=[*motion, art], image_operations_used=1,
        )
        yield Event(message=f"Your snow globe '{plaque.title}' is ready.\nSaved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": (designer, poet)}),
            ((designer, poet), join, make),
        ],
    )
