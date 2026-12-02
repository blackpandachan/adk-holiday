"""Holiday Action Figure: you (or anyone) as a boxed collectible figure with accessories.

form -> (figure designer | box copywriter) -> join -> one packaged-figure image -> page + unbox GIF

One image. A festive spin on the toy-box "action figure starter pack" prompts that took off
with GPT-4o images and the Nano Banana "figurine" trend: the person (or a photo you attach)
becomes a 1:12 figure sealed in a blister box with three accessories about their job.
"""
from __future__ import annotations

import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel, ConfigDict, Field

from ..motion import unbox_gif
from ..nodes.paid_image import TEXT_ONLY_MARKS, FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_motion, save_output
from ..render import GOLD, render_page
from ..schemas.contracts import CreationResult, CreativeBrief, LlmOutput
from ..styles import SEASONS, SURPRISE, pick, rng_for
from ..photos import ACCESSORY, STAR, extract_photos, has, load_references, save_photos, state_key
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "action_figure"
PHOTO_SLOTS = [STAR, ACCESSORY]  # you as the figure; a real object as a tray accessory

PACKAGING = {
    "blister card": "a classic hanging blister card: a tall printed backing card with a clear moulded "
                    "plastic bubble, a hang-tab hole at the top",
    "collector box": "a premium collector's window box: a sturdy printed box with a big clear "
                     "front window and a moulded tray inside",
    "80s retro": "an 80s toy-aisle box: chunky diagonal stripes, a starburst, a clear window, "
                 "slightly worn corners",
    "advent edition": "a holiday advent-calendar box: the figure sits behind an opened numbered "
                      "door, other little doors still closed around it",
}
BACKDROPS = ["a seamless signal-red backdrop", "a seamless electric-blue backdrop",
             "a seamless forest-green backdrop", "a seamless black backdrop with a hard rim light",
             "a seamless icy-white backdrop with blue shadows"]
FIGURE_NAMES = ["Captain Cocoa", "Sprint Claus", "The Deadline Elf", "Agent Mistletoe",
                "Turbo Tinsel", "Blizzard Boss", "Professor Jingle", "Sleighrunner"]


class FigureForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    figure_name: str = Field(default="", max_length=28)  # printed big on the box
    job: str = Field(default="", max_length=80)  # e.g. "product designer", "IT help desk"
    accessories: list[str] = Field(default_factory=list, max_length=3)  # leave empty to be surprised
    packaging: str = Field(default=SURPRISE, max_length=80)
    season: str = Field(default=SURPRISE, max_length=80)
    description: str = Field(default="", max_length=500)


class FigureSpec(LlmOutput):
    figure: str = Field(max_length=400)  # look and pose of the figure itself
    accessories: list[str] = Field(min_length=3, max_length=3)  # three small props in the tray
    box_colours: list[str] = Field(max_length=3)


class BoxCopy(LlmOutput):
    series: str = Field(max_length=30)  # e.g. "Holiday Heroes Series 1"
    slogan: str = Field(max_length=40)  # short, printed on the box
    blurb: str = Field(max_length=300)  # back-of-box story


def figure_prompt(name: str, spec: FigureSpec, copy: BoxCopy, packaging: str, backdrop: str,
                  season: str, has_photo: bool, star_image: int = 1,
                  accessory_image: int | None = None) -> str:
    star = (f"The figure is a toy version of the person, pet or toy in Image {star_image}: keep "
            "their face and likeness clearly recognisable as a sculpted, painted figure. "
            if has_photo else "")
    if accessory_image:
        star += (f"One of the tray accessories is a tiny moulded toy version of the object in "
                 f"Image {accessory_image}. ")
    return (
        "A product photo for a sports brand's limited holiday collectible: a 1:12 scale "
        f"articulated action figure sealed in {PACKAGING.get(packaging, packaging)}. {star}"
        f"The figure: {spec.figure} Beside it in the moulded tray, three accessories: "
        f"{', '.join(spec.accessories)}. The box art is in {', '.join(spec.box_colours)} with "
        f"festive touches for {SEASONS.get(season, season)}, and prints exactly these words: the "
        f"name \"{name.upper()}\" in huge condensed italic capitals across the top, "
        f"\"{copy.series}\" in a small band, and \"{copy.slogan}\" in a starburst. Shot "
        f"straight on, slightly from below, standing on a glossy surface against {backdrop}, "
        "hard studio key light with a bright highlight sweeping across the plastic window, "
        "crisp toy-photography detail, the whole box in frame with a little space around it."
    )[:2000]


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, FigureForm)
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        rnd = rng_for(ctx.session.id, "figure")
        form = form.model_copy(update={
            "figure_name": form.figure_name.strip() or rnd.choice(FIGURE_NAMES),
            "packaging": pick(form.packaging, PACKAGING, rnd),
            "season": pick(form.season, SEASONS, rnd)})
        state: dict[str, Any] = {"figure_form": form.model_dump(), "figure_backdrop": rnd.choice(BACKDROPS)}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        yield Event(message=f"Sculpting '{form.figure_name}' in a {form.packaging}"
                            + (", modelled on your photo" if "star" in photos else "")
                            + (", with your object as an accessory" if "accessory" in photos else "")
                            + ". Making 1 image (about 3 cents).", state=state)
        yield Event(route="ok", output=json.dumps({**form.model_dump(), "has_photo_star": "star" in photos,
                                                    "has_photo_accessory": "accessory" in photos,
                                                    "season_detail": SEASONS.get(form.season, form.season)}))

    designer = make_agent(
        f"{p}_figure_designer", role="character_designer", model_for=model_for, output_schema=FigureSpec,
        instruction=(
            "You are Jingle, lead toy designer for a sports brand's holiday collectibles line. From "
            "the form (JSON in the user message) design the action figure: 'figure' describes, in "
            "two or three concrete sentences, the figure's outfit (sporty winter kit in bold "
            "colours, sneakers, one festive accessory like a knitted hat) and a heroic, slightly "
            "funny pose that suits the job. If has_photo_star is true, the figure is modelled on "
            "an attached photo: describe outfit and pose only, never body, age or other personal "
            "traits. 'accessories' are exactly three small props for the tray: use the user's "
            "accessories if given, otherwise invent ones that joke kindly about the job plus one "
            "sporty one (a tiny sneaker, a mini trophy, a whistle). If has_photo_accessory is "
            "true, the first accessory is 'the object from the photo, as a tiny toy'. 'box_colours': two or three "
            "bold colour names. No brand names anywhere."
        ),
    )
    writer = make_agent(
        f"{p}_box_copywriter", role="copywriter", model_for=model_for, output_schema=BoxCopy,
        instruction=(
            "You are Tinsel, the toy-box copywriter. From the form (JSON in the user message) "
            "write: 'series', a short line-up name like 'Holiday Heroes Series 1' (at most 4 "
            "words); 'slogan', a punchy starburst line of at most 4 words that jokes about the job "
            "(like 'Now with turbo inbox!'); 'blurb', two short back-of-box sentences about this "
            "figure's festive powers. Warm, funny, never about appearance."
        ),
    )
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_make")
    async def make(ctx: Context, node_input: dict[str, Any]):
        spec = as_model(node_input[f"{p}_figure_designer"], FigureSpec)
        copy = as_model(node_input[f"{p}_box_copywriter"], BoxCopy)
        form = ctx.state["figure_form"]
        refs = await load_references(ctx, CHALLENGE, PHOTO_SLOTS)
        brief = CreativeBrief(
            title=form["figure_name"], description=copy.blurb[:350],
            image_prompt=figure_prompt(form["figure_name"], spec, copy, form["packaging"],
                                       ctx.state["figure_backdrop"], form["season"],
                                       has(ctx.state, CHALLENGE, "star"),
                                       refs.index_of("The STAR") or 1,
                                       refs.index_of("The ACCESSORY")),
            color_palette=spec.box_colours[:8], visual_style="toy photography", aspect_ratio="4:5")
        try:
            art = await generate_artwork(ctx, brief, slot="figure", challenge_id=CHALLENGE,
                                         references=refs, marks=TEXT_ONLY_MARKS)
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        img = await ctx.load_artifact(art.filename, version=art.version)
        page = render_page(img.inline_data.data, title=form["figure_name"],
                           subtitle=f"{copy.series} - {form['job']}" if form.get("job") else copy.series,
                           kicker="Action Figure", footer="Batteries not included", accent=GOLD)
        card = await save_output(ctx, CHALLENGE, "figure-card.png", page, "image/png")
        data = img.inline_data.data
        motion = await save_motion(ctx, CHALLENGE, "unboxing.gif", lambda: unbox_gif(data))
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=form["figure_name"],
            description=f"{copy.slogan} {copy.blurb} Accessories: {', '.join(spec.accessories)}.",
            artwork=card, extra_artifacts=[*motion, art], image_operations_used=1)
        yield Event(message=f"'{form['figure_name']}' is boxed and ready for the shelf.\nSaved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(name=name, edges=[
        ("START", intake),
        (intake, {"ok": (designer, writer)}),
        ((designer, writer), join, make),
    ])
