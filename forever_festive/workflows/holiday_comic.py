"""Office Holiday Comic: a four-panel strip about your team's holidays, lettered by the model.

form -> (writer | look director) -> join -> one 2x2 comic page -> masthead page + panel GIF

One image. Inspired by the image-model launch demos (OpenAI's GPT-4o image post and
Google's Nano Banana Pro post both lead with multi-panel comics and legible lettering):
the script is structured first (four panels, one short line each), then turned into one
deterministic image prompt, so the words in the bubbles are exactly the writer's words.
"""
from __future__ import annotations

import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel, ConfigDict, Field

from ..motion import panels_gif
from ..nodes.paid_image import TEXT_ONLY_MARKS, FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_motion, save_output
from ..render import RED, render_page
from ..schemas.contracts import CreationResult, CreativeBrief, LlmOutput
from ..styles import SEASONS, SURPRISE, pick, rng_for
from ..photos import CAST, extract_photos, load_references, save_photos, state_key
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "holiday_comic"
# Consistent characters from photos (Google's consistent-imagery pattern): up to three cast members.
PHOTO_SLOTS = CAST

PREMISES = {
    "secret santa chaos": "the Secret Santa draw goes wrong in an escalating, very specific way",
    "the last mince pie": "the whole team quietly plots to get the last festive treat in the kitchen",
    "out of office": "someone tries to write the perfect out-of-office reply before the break",
    "party playlist": "the team fights over the holiday party playlist",
    "sneaker unboxing": "a parcel of limited holiday sneakers arrives and nobody can wait",
    "snow day standup": "the daily stand-up happens during a blizzard, in increasingly odd places",
    "santa's sprint review": "Santa's elves run a sprint review the night before the big launch",
}
STYLES = {
    "sunday funnies": "a classic newspaper Sunday comic: clean ink lines, flat bright colours, Ben-Day dots",
    "manga": "black-and-white manga with screentone shading, speed lines and big expressive reactions",
    "risograph zine": "a two-colour risograph zine in fluorescent pink and teal with slight misregistration and grain",
    "superhero": "a bold 80s superhero comic: heavy blacks, dramatic angles, saturated primaries",
    "clear line": "European clear-line comic art: uniform outlines, flat colours, detailed backgrounds",
}


class ComicForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    department: str = Field(default="", max_length=60)
    premise: str = Field(default=SURPRISE, max_length=160)  # a premise key or your own idea
    style: str = Field(default=SURPRISE, max_length=80)
    cast: str = Field(default="", max_length=160)  # e.g. "a sleepy designer, a very organised PM"
    season: str = Field(default=SURPRISE, max_length=80)
    description: str = Field(default="", max_length=500)


class Panel(BaseModel):
    scene: str = Field(max_length=220)  # what we see: who, where, action, camera
    speaker: str = Field(max_length=30)
    line: str = Field(max_length=70)  # the words in the bubble, short so they letter cleanly


class ComicScript(LlmOutput):
    title: str = Field(max_length=40)
    characters: str = Field(max_length=400)  # fixed look of each character, reused in every panel
    panels: list[Panel] = Field(min_length=4, max_length=4)


class ComicLook(LlmOutput):
    palette: list[str] = Field(max_length=5)
    setting: str = Field(max_length=250)  # the one place the strip happens, concretely
    sports_twist: str = Field(max_length=160)  # one sport-brand detail that recurs


def comic_prompt(script: ComicScript, look: ComicLook, style: str) -> str:
    """The whole page in one prompt, panel by panel, words in quotes (ordered as the guides
    suggest: purpose, layout, characters, panels, style, lettering)."""
    panels = " ".join(
        f"Panel {i}: {p.scene.rstrip('.')}. {p.speaker} says in a speech bubble: \"{p.line.strip()}\""
        for i, p in enumerate(script.panels, start=1))
    return (
        "A four-panel comic page for a sports brand's internal holiday zine. Layout: a 2x2 grid "
        "of four equal square panels with thick black borders and even white gutters, read left "
        f"to right, top to bottom. Setting: {look.setting}. Characters, drawn identically in "
        f"every panel: {script.characters} {panels} Recurring detail: {look.sports_twist}. "
        f"Art style: {STYLES.get(style, style)}, palette of {', '.join(look.palette)}. Lettering: "
        "bold hand-lettered comic capitals in white speech bubbles with black outlines, one "
        "bubble per panel, every word spelled exactly as quoted; no other text, no captions, "
        "no title, no panel numbers."
    )[:2000]


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, ComicForm)
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        rnd = rng_for(ctx.session.id, "comic")
        form = form.model_copy(update={"premise": pick(form.premise, PREMISES, rnd),
                                       "style": pick(form.style, STYLES, rnd),
                                       "season": pick(form.season, SEASONS, rnd)})
        state: dict[str, Any] = {"comic_form": form.model_dump()}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        yield Event(message=f"Commissioning a {form.style} strip: {form.premise}"
                            + (f", starring {form.department}" if form.department else "")
                            + (f", drawing {len(photos)} cast member(s) from your photos" if photos else "")
                            + ". Making 1 image (about 3 cents).", state=state)
        yield Event(route="ok", output=json.dumps({
            **form.model_dump(), "photo_cast": sorted(int(r.split("_")[1]) for r in photos), "premise_detail": PREMISES.get(form.premise, form.premise),
            "style_detail": STYLES.get(form.style, form.style),
            "season_detail": SEASONS.get(form.season, form.season)}))

    writer = make_agent(
        f"{p}_writer", role="copywriter", model_for=model_for, output_schema=ComicScript,
        instruction=(
            "You are Tinsel, the staff cartoonist of a sports brand's internal holiday zine. From "
            "the form (JSON in the user message) write a four-panel office comic about "
            "premise_detail, for the department if one is given, with the cast if one is given "
            "(otherwise invent two or three colleagues by job, never by real name). Panel 1 sets "
            "up, panels 2 and 3 escalate, panel 4 lands a kind punchline. Each panel: 'scene' says "
            "who is where doing what and the camera (close-up, wide, over the shoulder) in one "
            "sentence; 'speaker' names one character; 'line' is what they say, at most 8 words, "
            "plain words that are easy to letter. 'characters' fixes each character's look in a "
            "few concrete words (hair, outfit colours, one prop) so they stay identical across "
            "panels; dress them in sporty knitwear and sneakers. photo_cast lists cast members who come "
            "from attached photos: call them exactly 'Cast 1', 'Cast 2', 'Cast 3' (by number), "
            "describe only their outfit and one prop, never their body, age or other personal "
            "traits, and make them the main characters. Funny, warm and inclusive; tease "
            "situations, never people. Title: 2 to 4 words."
        ),
    )
    look = make_agent(
        f"{p}_look_director", role="art_director", model_for=model_for, output_schema=ComicLook,
        instruction=(
            "You are Jingle, art director of the zine. From the form (JSON in the user message) "
            "pick a palette of three to five colour names that suits style_detail and "
            "season_detail, one concrete setting for the whole strip (a real-feeling office, "
            "warehouse, stadium concourse or design studio dressed for the holiday), and one "
            "sports-brand detail that recurs in every panel (a sneaker wall, a tiny basketball "
            "hoop over the bin, a running track taped on the carpet). No brand names."
        ),
    )
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_draw")
    async def draw(ctx: Context, node_input: dict[str, Any]):
        script = as_model(node_input[f"{p}_writer"], ComicScript)
        style = as_model(node_input[f"{p}_look_director"], ComicLook)
        form = ctx.state["comic_form"]
        brief = CreativeBrief(title=script.title, description=form["premise"][:350],
                              image_prompt=comic_prompt(script, style, form["style"]),
                              color_palette=style.palette[:8], visual_style=form["style"][:120],
                              aspect_ratio="1:1")
        refs = await load_references(ctx, CHALLENGE, PHOTO_SLOTS)
        if refs:
            cast = "; ".join(f"Cast {lbl.split()[2].rstrip(':')} is drawn from Image {i}"
                             for i, lbl in enumerate(refs.labels, 1))
            brief = brief.model_copy(update={"image_prompt": (
                f"Characters from the attached photos: {cast}. They look the same in every panel. "
                + brief.image_prompt)[:2000]})
        try:
            art = await generate_artwork(ctx, brief, slot="comic", challenge_id=CHALLENGE,
                                         references=refs, marks=TEXT_ONLY_MARKS)
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        img = await ctx.load_artifact(art.filename, version=art.version)
        page = render_page(img.inline_data.data, title=script.title,
                           subtitle=(f"A {form['department']} holiday story" if form.get("department")
                                     else "A holiday office story"),
                           kicker="Holiday Comic", footer=f"{form['style']} edition", accent=RED)
        card = await save_output(ctx, CHALLENGE, "comic-page.png", page, "image/png")
        data = img.inline_data.data
        motion = await save_motion(ctx, CHALLENGE, "panels.gif", lambda: panels_gif(data))
        lines = "\n".join(f"{i}. {p_.speaker}: {p_.line}" for i, p_ in enumerate(script.panels, 1))
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=script.title,
            description=lines, artwork=card, extra_artifacts=[*motion, art], image_operations_used=1)
        yield Event(message=f"'{script.title}' is lettered and printed.\nSaved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(name=name, edges=[
        ("START", intake),
        (intake, {"ok": (writer, look)}),
        ((writer, look), join, draw),
    ])
