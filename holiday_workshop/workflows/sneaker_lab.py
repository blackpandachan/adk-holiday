"""01 North Pole Design Studio (sneaker_lab): reference-conditioned design with a bounded maker-checker cycle.

form -> creative director -> make (image, conditioned on the approved silhouette)
     -> check (Frost sees generated + reference) -> pass: card
                                                -> revise (once, if a credit is left): make
                                                -> otherwise: private draft card
At most 2 paid images per run, disclosed up front.
"""
from __future__ import annotations

import re
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import save_motion, describe_saved, save_output
from ..nodes.product_review import review_artwork
from ..render import CardSpec, render_card, render_poster
from ..review import Product, catalog, resolve_reference
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief, LlmOutput
from ..services import get_services
from ..styles import PALETTES, SEASONS, SURPRISE, pick, rng_for
from ..motion import SHEET_ASPECT, TURNTABLE_PROMPT, cycle_gif, slice_grid, spin_gif
from ..art_direction import CARD_FRAMING, culture_for, director_rules
from ..photos import INSPIRATION, PRODUCT, extract_photos, load_references, save_photos, state_key
from .common import (ModelFor, as_model, default_model_for,
                     make_agent, parse_form, uploaded_product)


MATERIAL_DECK = ["crushed velvet", "faux fur trim", "knitted wool", "metallic leather",
                 "candy-cane striped suede", "glitter TPU", "quilted puffer nylon", "cork and felt",
                 "glow-in-the-dark piping", "tartan flannel", "frosted translucent rubber"]
SCENES = {
    "home turf": "the silhouette's own sport culture (culture_direction), given one festive twist",
    "studio": ("a campaign studio shot: the shoe floating at a dynamic three-quarter angle above a "
               "seamless single-colour paper backdrop, hard flash, a crisp graphic shadow below"),
    "launch": ("caught mid-air at the instant it launches off a snow-packed kerb, a spray of powder "
               "snow frozen by flash, motion streaks behind"),
    "snow globe": "the shoe inside a giant snow globe on a stadium pitch, swirling flakes, glass reflections",
    "workshop bench": ("on Santa's sneaker-lab bench at night: lasts, cutting mats and spools of red "
                       "thread, one hard desk lamp, everything else in deep shadow"),
    "gift box": "exploding out of a red gift box, ribbon and tissue paper flying, hard top light",
    "ice sculpture": "on a carved ice plinth in a frozen hall, cold blue light, one red rim light",
    "claymation": "as a claymation miniature on a stop-motion race track set",
}


def _product(state) -> Product:
    pid = state["sneaker_form"]["product_id"]
    return uploaded_product() if pid == "upload" else catalog()[pid]

CHALLENGE = "sneaker_lab"
PHOTO_SLOTS = [PRODUCT, INSPIRATION]  # any shoe to design on; a pattern or photo to borrow colours from
MAX_ATTEMPTS = 2


class CampaignCopy(LlmOutput):
    tagline: str = Field(max_length=90)
    launch_copy: str = Field(max_length=300)
    drop_date: str = Field(max_length=40)

    @field_validator("drop_date")
    @classmethod
    def _no_year(cls, v: str) -> str:
        """A fictional drop has no year: models like to date it in the past (seen live: 2025)."""
        return re.sub(r",?\s*(19|20)\d\d\b", "", v).strip() or v


class SneakerForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str | None = None  # None: your attached photo, or the default silhouette
    theme: str = Field(default=SURPRISE, max_length=80)  # a season key or your own idea
    palette: str | list[str] = Field(default=SURPRISE)  # a palette name or your own colours
    materials: list[str] = Field(default_factory=list, max_length=4)
    scene: str = Field(default=SURPRISE, max_length=80)  # how the shoe is shown
    description: str = Field(default="", max_length=500)
    # Mini campaign after the hero: 2 colorway variants (2 more images), name, copy and a poster.
    campaign: bool = True
    # With the campaign: a 360 spin GIF from one turntable contact-sheet image (1 more image).
    spin: bool = True

    @field_validator("product_id")
    @classmethod
    def _approved(cls, v: str | None) -> str | None:
        if v is not None and v not in catalog():
            raise ValueError("not an approved product")
        return v


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, SneakerForm)
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Choose one of: {', '.join(catalog())}. Nothing was spent.",
                        route="invalid")
            return
        svc = get_services()
        user = ctx.get_invocation_context().user_id
        svc.ledger.ensure_wallet(user, svc.default_image_limit)
        remaining = svc.ledger.wallet(user)["remaining"]
        if remaining < 1:
            yield Event(message="This session has reached its image limit (FESTIVE_MAX_IMAGES). Restart the app to reset it.", route="invalid")
            return
        max_attempts = min(MAX_ATTEMPTS, remaining)
        state = {}
        if photos:
            state[state_key(CHALLENGE)] = saved = await save_photos(ctx, CHALLENGE, photos)
        if "product" in photos and form.product_id is None:
            state["sneaker_upload"] = saved["product"]
            form = form.model_copy(update={"product_id": "upload"})
        elif form.product_id is None:  # Surprise me: any catalog product, seeded per run
            form = form.model_copy(update={
                "product_id": rng_for(ctx.session.id, "sneaker-product").choice(sorted(catalog()))})
        rnd = rng_for(ctx.session.id, "sneaker")
        palette = form.palette
        if isinstance(palette, str):
            key = pick(palette, PALETTES, rnd)
            palette = PALETTES.get(key, [key])
        form = form.model_copy(update={
            "theme": pick(form.theme, SEASONS, rnd),
            "palette": palette,
            "materials": form.materials or rnd.sample(MATERIAL_DECK, 2),
            "scene": pick(form.scene, SCENES, rnd),
        })
        product = _product({"sneaker_form": form.model_dump()})
        yield Event(
            message=(("Borrowing colours from your inspiration photo. " if "inspiration" in photos else "")
                     + f"Designing on the {product.name} silhouette: {form.theme}, "
                     f"{', '.join(form.palette)}, {' and '.join(form.materials)}, {form.scene} scene. "
                     "Making 1 image, and "
                     f"{'1 more if Frost asks for one revision' if max_attempts > 1 else 'no revision (image limit nearly reached)'}."),
            state={**state, "sneaker_form": form.model_dump(), "sneaker_attempt": 0,
                   "sneaker_max_attempts": max_attempts, "sneaker_revision": ""},
        )
        yield Event(output={"form": form.model_dump(), "product": product.model_dump(),
                            "season_flavour": SEASONS.get(form.theme, form.theme),
                            "scene_direction": SCENES.get(form.scene, form.scene),
                            "culture_direction": culture_for(product.product_id),
                            "has_inspiration_photo": "inspiration" in photos}, route="ok")

    director = make_agent(
        f"{p}_creative_director", role="creative_director", model_for=model_for,
        output_schema=CreativeBrief, output_key="sneaker_brief",
        instruction=(
            "You are Jingle, creative director of the North Pole Design Studio, making a PUMA holiday "
            "campaign. The user message holds the employee's form and the approved product. Design "
            "ONE fictional holiday colorway of that exact silhouette: keep its shape and construction "
            "(silhouette_notes), apply the theme (season_flavour), palette and materials to specific "
            "panels (toe, quarter, heel, side stripe, sole), and give it a short, punchy name (two or "
            "three words, no product name). The shot follows scene_direction; draw its energy from "
            "culture_direction, the silhouette's own sport culture. image_prompt: one single shoe, "
            "matching the reference silhouette exactly, no people. If has_inspiration_photo is true, "
            "an inspiration image is attached: say which of its colours, patterns or textures go "
            "on which panels. aspect_ratio 4:5."
            + director_rules(CARD_FRAMING)
        ),
    )

    @node(name=f"{p}_make")
    async def make(ctx: Context, node_input: Any):
        brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"])
        product = _product(ctx.state)
        attempt = int(ctx.state["sneaker_attempt"]) + 1
        revision = ctx.state.get("sneaker_revision") or ""
        prompt = brief.image_prompt + (f" Revision: {revision}" if revision else "")
        ref_part = await resolve_reference(ctx, "sneaker_upload", product)
        refs = await load_references(ctx, CHALLENGE, [INSPIRATION])
        if ref_part is not None:  # the shoe always comes first, with the "keep its shape" label
            refs.parts.insert(0, ref_part)
            refs.labels.insert(0, PRODUCT.prompt_label)
        try:
            art = await generate_artwork(
                ctx, brief.model_copy(update={"image_prompt": prompt[:2000]}), slot="sneaker",
                attempt=attempt, challenge_id=CHALLENGE, references=refs,
            )
        except FriendlyStop as e:
            if ctx.state.get("sneaker_artwork"):  # a revision failed: keep the first design
                yield Event(message=f"{e} Keeping your first design as a private draft.", route="draft")
            else:
                yield Event(message=str(e), route="stopped")
            return
        yield Event(state={"sneaker_attempt": attempt}, output=art.model_dump(), route="made")

    @node(name=f"{p}_check")
    async def check(ctx: Context, node_input: Any):
        art = as_model(node_input, ArtifactReference)
        brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"])
        product = _product(ctx.state)
        review = await review_artwork(ctx, art, brief, product,
                                      await resolve_reference(ctx, "sneaker_upload", product))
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
        product = _product(ctx.state)
        img = await ctx.load_artifact(art.filename, version=art.version)
        png = render_card(img.inline_data.data, CardSpec(
            title=brief.title, subtitle=f"{product.name} - North Pole Design Studio",
            body=brief.description,
            footer="Frost approved" if passed else "Private draft: " + "; ".join(review["issues"]),
            kicker="Design Studio",
        ))
        card = await save_output(ctx, CHALLENGE, "card.png", png, "image/png")
        version = card.version
        attempts = int(ctx.state["sneaker_attempt"])
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=brief.title,
            description=brief.description,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[art], review_status="pass" if passed else "private_draft",
            image_operations_used=attempts,
        )
        yield Event(message=f"'{brief.title}' is ready after {attempts} image(s)"
                            + ("." if passed else ", saved as a private draft.")
                            + f"\nSaved to {describe_saved(CHALLENGE, ctx.session.id, card)}",
                    state={"sneaker_result": result.model_dump()})
        campaign = ctx.state["sneaker_form"].get("campaign", True)
        if campaign:
            spin = ctx.state["sneaker_form"].get("spin", True)
            yield Event(message="Now the campaign: two more colorways, launch copy and a poster"
                                + (", then a 360 spin (3 more images)." if spin else " (2 more images)."))
        yield Event(output=result.model_dump(), route="campaign" if campaign else "done")

    def colorway(slot: str):
        @node(name=f"{p}_colorway_{slot}")
        async def make_colorway(ctx: Context, node_input: Any):
            hero = ArtifactReference.model_validate(ctx.state["sneaker_artwork"])
            hero_part = await ctx.load_artifact(hero.filename, version=hero.version)
            form = ctx.state["sneaker_form"]
            # One shared draw for both slots, so the two colorways always differ.
            options = sorted(k for k, v in PALETTES.items() if v != form["palette"])
            name = rng_for(ctx.session.id, "colorways").sample(options, 2)[slots.index(slot)]
            brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"]).model_copy(update={
                # Preserve/Generate split, as in Google's Creative Studio edit templates.
                "image_prompt": ("Preserve (do not change): the shoe in Image 1, its shape, panels, "
                                 "materials and stitching, the camera angle, lighting, scene and "
                                 f"background. Generate: the same shot in a '{name}' colorway, "
                                 f"{', '.join(PALETTES[name])}, applied panel by panel. Only the "
                                 "colours of the shoe change."),
            })
            try:
                art = await generate_artwork(ctx, brief, slot=f"colorway-{slot}",
                                             challenge_id=CHALLENGE, references=[hero_part])
            except FriendlyStop as e:
                return {"name": name, "artwork": None, "note": str(e)}
            return {"name": name, "artwork": art.model_dump(), "note": ""}
        return make_colorway

    slots = ("a", "b")
    colorways = [colorway(s) for s in slots]
    copywriter = make_agent(
        f"{p}_copywriter", role="copywriter", model_for=model_for,
        output_schema=CampaignCopy, output_key="sneaker_copy",
        instruction=(
            "You are Tinsel, copywriter of the North Pole Design Studio. The user message holds a "
            "fictional limited-edition holiday sneaker concept; keep its name exactly as given. "
            "Write a tagline (up to eight words) in the spirit of 'Even Santa needs a "
            "performance upgrade', two sentences of tongue-in-cheek launch copy, and a fictional "
            "'drop date' on a holiday, written as a day and month only (no year, so it never "
            "lands in the past). It is a fictional concept: never claim it is for sale."
        ),
    )
    campaign_join = JoinNode(name=f"{p}_campaign_join")

    @node(name=f"{p}_poster")
    async def poster(ctx: Context, node_input: dict[str, Any]):
        copy = as_model(node_input[f"{p}_copywriter"], CampaignCopy)
        hero = ArtifactReference.model_validate(ctx.state["sneaker_artwork"])
        hero_bytes = (await ctx.load_artifact(hero.filename, version=hero.version)).inline_data.data
        thumbs = []
        for slot in ("a", "b"):
            cw = node_input[f"{p}_colorway_{slot}"]
            if cw.get("artwork"):
                ref = ArtifactReference.model_validate(cw["artwork"])
                part = await ctx.load_artifact(ref.filename, version=ref.version)
                thumbs.append((cw["name"], part.inline_data.data))
        result = CreationResult.model_validate(ctx.state["sneaker_result"])
        name = result.title  # the card's name, so the card and the poster agree
        png = render_poster(hero_bytes, thumbs, title=name, tagline=copy.tagline,
                            body=f"{copy.launch_copy} Drops {copy.drop_date}.",
                            kicker="Design Studio")
        poster_ref = await save_output(ctx, CHALLENGE, "poster.png", png, "image/png")
        motion = await save_motion(ctx, CHALLENGE, "colorways.gif", lambda: cycle_gif(
            [hero_bytes, *(b for _, b in thumbs)], [name] + [f"{n} colorway" for n, _ in thumbs])) \
            if thumbs else []
        result = result.model_copy(update={
            "artwork": poster_ref,
            "extra_artifacts": [*motion, *result.extra_artifacts, result.artwork],
            "image_operations_used": result.image_operations_used + len(thumbs),
        })
        yield Event(state={"sneaker_result": result.model_dump()},
                    message=f"Campaign poster for '{name}' is ready.\nSaved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, poster_ref)}")
        yield Event(output=result.model_dump())

    @node(name=f"{p}_spin")
    async def spin(ctx: Context, node_input: Any):
        """360 spin: one contact-sheet image of 8 turntable views, looped into a GIF locally."""
        result = CreationResult.model_validate(ctx.state["sneaker_result"])
        if not ctx.state["sneaker_form"].get("spin", True):
            yield Event(output=result.model_dump())
            return
        hero = ArtifactReference.model_validate(ctx.state["sneaker_artwork"])
        hero_part = await ctx.load_artifact(hero.filename, version=hero.version)
        backdrop = ctx.state["sneaker_form"]["palette"][0]
        brief = CreativeBrief.model_validate(ctx.state["sneaker_brief"]).model_copy(update={
            "image_prompt": TURNTABLE_PROMPT.format(backdrop=backdrop), "aspect_ratio": SHEET_ASPECT})
        try:
            sheet = await generate_artwork(ctx, brief, slot="spin-sheet", challenge_id=CHALLENGE,
                                           references=[hero_part])
        except FriendlyStop as e:
            yield Event(message=f"No 360 spin this time: {e}")
            yield Event(output=result.model_dump())
            return
        data = (await ctx.load_artifact(sheet.filename, version=sheet.version)).inline_data.data
        gif = await save_output(ctx, CHALLENGE, "spin.gif", spin_gif(slice_grid(data)), "image/gif")
        result = result.model_copy(update={
            "extra_artifacts": [gif, *result.extra_artifacts, sheet],
            "image_operations_used": result.image_operations_used + 1,
        })
        yield Event(message=f"360 spin is ready.\nSaved to {describe_saved(CHALLENGE, ctx.session.id, gif)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": director}),
            (director, make),
            (make, {"made": check, "draft": finish}),  # "stopped" ends the run
            (check, {"pass": finish, "draft": finish, "revise": make, "blocked": blocked}),
            (finish, {"campaign": (*colorways, copywriter)}),  # "done" ends here
            ((*colorways, copywriter), campaign_join, poster, spin),
        ],
    )
