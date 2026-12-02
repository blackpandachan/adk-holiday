"""Ugly Sweater Championship: parallel concepts, creative judging, human pick.

form -> (designer A | designer B | designer C) -> join -> persist options
     -> judge (Frost) -> you pick via RequestInput -> art director -> image -> card

Each run deals three designers a random angle from a deck of ten, and the sweater can be
worn by anyone from a corgi to a yeti. No image is made before you pick. Cancel is free.
"""
from __future__ import annotations

from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import JoinNode, node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..motion import stamp_gif
from ..outputs import save_motion, describe_saved, save_output
from ..render import CardSpec, render_card
from ..schemas.contracts import (ArtifactReference, LlmOutput, Concept, ConceptSelection, ConceptSet,
                                 CreationResult, CreativeBrief)
from ..styles import SEASONS, SURPRISE, rng_for
from ..styles import pick as pick_option
from ..art_direction import CARD_FRAMING, director_rules
from ..photos import WEARER, extract_photos, load_references, save_photos, state_key
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "ugly_sweater"
PHOTO_SLOTS = [WEARER]  # you, your pet or a toy models the winning sweater (an image edit)
PHOTO_WEARER = "the person, pet or toy in the attached photo (keep them recognisable)"
SLOTS = ("a", "b", "c")
# Each run deals three of these to the designers, so the options really differ.
ANGLE_DECK = [
    "maximalist: every festive motif at once, clashing patterns, 3D pom-poms",
    "a sports twist: winter-games icons knitted into the pattern, team-jersey energy",
    "a visual pun: one absurd joke that pays off when you look closely",
    "light-up chaos: battery-pack LEDs, blinking noses, a tiny working disco ball",
    "3D attachments: a stuffed reindeer head, jingle bells, a tinsel mohawk",
    "office life: spreadsheets, sticky notes and coffee cups as holiday ornaments",
    "food fight: knitted gingerbread, cocoa mugs and a pizza tree topper",
    "retro ski lodge: 1970s geometric snowflakes in clashing oranges and teals",
    "the cat's sweater: designed BY a cat, mostly yarn balls and judgement",
    "too much tinsel: more fringe than sweater, sheds glitter everywhere",
]
WEARERS = {
    "mannequin": "a classic store mannequin",
    "corgi": "a proud corgi",
    "cat": "an unimpressed fluffy cat",
    "snowman": "a cheerful snowman",
    "yeti": "a gentle giant yeti",
    "robot": "a vintage tin robot",
    "reindeer": "a reindeer standing upright",
    "llama": "a fabulous llama",
    "grandpa polar bear": "a polar bear grandpa in reading glasses",
}
KNITS = {
    "chunky knit": "chunky hand-knit wool with visible stitches",
    "cross-stitch": "tight cross-stitch embroidery on knit",
    "sequins": "sequins, beads and a few LED lights",
    "crochet": "granny-square crochet patchwork",
    "felt appliqué": "felt appliqué shapes stitched onto the knit",
}


class SweaterForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: str = Field(default=SURPRISE, max_length=80)
    absurdity: int = Field(default=4, ge=1, le=5)
    department_joke: str = Field(default="", max_length=120)
    style: str = Field(default=SURPRISE, max_length=80)  # knit style
    wearer: str = Field(default=SURPRISE, max_length=80)
    description: str = Field(default="", max_length=500)


class DesignerConcept(LlmOutput):
    """What one designer returns; the workflow assigns the concept_id."""

    title: str = Field(max_length=80)
    description: str = Field(max_length=300)


class Verdict(LlmOutput):
    concept_id: str
    ugliness: int = Field(ge=1, le=10)
    comment: str = Field(max_length=160)


class Judging(LlmOutput):
    verdicts: list[Verdict] = Field(min_length=3, max_length=3)
    favourite: str


def _parse_reply(raw: Any) -> ConceptSelection | None:
    """Accept {"concept_id": "b"}, {"cancel": true}, a bare "b"/"cancel", or a wrapped result."""
    if isinstance(raw, dict) and set(raw) == {"result"}:
        raw = raw["result"]
    if isinstance(raw, dict):
        # ADK 2.15 fills fields the user omitted with None (e.g. {"concept_id": "b", "cancel": None}).
        raw = {k: v for k, v in raw.items() if v is not None}
    if isinstance(raw, str):
        # adk web sends whatever the person typed, e.g. "b", "B)", "option c" or "cancel".
        raw = raw.strip().lower().rstrip(").:!")
        if raw.startswith("option "):
            raw = raw[len("option "):]
        raw = {"cancel": True} if raw == "cancel" else {"concept_id": raw}
    try:
        return ConceptSelection.model_validate(raw)
    except ValidationError:
        return None


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, SweaterForm)
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was generated or spent.", route="invalid")
            return
        rnd = rng_for(ctx.session.id, "sweater")
        form = form.model_copy(update={
            "theme": pick_option(form.theme, SEASONS, rnd),
            "style": pick_option(form.style, KNITS, rnd),
            "wearer": pick_option(form.wearer, WEARERS, rnd),
        })
        angles = rnd.sample(ANGLE_DECK, 3)
        if photos:
            form = form.model_copy(update={"wearer": "your star"})
        state = {"sweater_form": form.model_dump()}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        state.update({f"sweater_angle_{slot}": a for slot, a in zip(SLOTS, angles)})
        yield Event(message=f"Three designers are sketching {form.style} sweaters for {form.wearer}, "
                            f"theme: {form.theme}.", state=state)
        yield Event(output=form.model_dump_json(), route="ok")

    designers = [
        make_agent(
            f"{p}_designer_{slot}", role="creative_director", model_for=model_for,
            output_schema=DesignerConcept,
            instruction=(
                "You are one of Jingle's sweater designers. From the employee's form (JSON in the "
                "user message) invent ONE ugly holiday sweater concept. Your angle: "
                f"{{sweater_angle_{slot}}}. Match "
                "the absurdity level (1 tame, 5 outrageous). A department joke, if given, must stay "
                "light and kind. Title up to six words; description up to three short sentences, under 300 characters, "
                "describing only the sweater (its knit motifs and decorations), not who wears it or the setting."
            ),
        )
        for slot in SLOTS
    ]
    join = JoinNode(name=f"{p}_concepts_join")

    def collect(node_input: dict[str, Any]):
        concepts = []
        for slot in SLOTS:
            d = as_model(node_input[f"{p}_designer_{slot}"], DesignerConcept)
            concepts.append(Concept(concept_id=slot, title=d.title, description=d.description))
        options = ConceptSet(concepts=concepts)
        # Persist the immutable option set BEFORE asking; the reply is validated against it.
        return Event(output=options.model_dump_json(), state={"sweater_options": options.model_dump()})

    judge = make_agent(
        f"{p}_judge", role="reviewer", model_for=model_for, output_schema=Judging,
        output_key="sweater_judging",
        instruction=(
            "You are Frost, head judge of the Ugly Sweater Championship. The user message holds "
            "three concepts with ids a, b and c. Give each an ugliness score from 1 to 10 and a "
            "one-line, good-natured comment, then name your favourite id. Judge creativity, never people."
        ),
    )

    @node(name=f"{p}_pick", rerun_on_resume=True)
    def pick(ctx: Context, node_input: Any):
        options = ConceptSet.model_validate(ctx.state["sweater_options"])
        judging = Judging.model_validate(ctx.state.get("sweater_judging") or node_input)
        verdicts = {v.concept_id: v for v in judging.verdicts}
        # Frost's favourite is the ugliest; the judge's own pick only breaks ties.
        top = max((v.ugliness for v in judging.verdicts), default=0)
        if verdicts.get(judging.favourite) is None or verdicts[judging.favourite].ugliness < top:
            judging = judging.model_copy(update={"favourite": next(
                v.concept_id for v in judging.verdicts if v.ugliness == top)})
        asks = int(ctx.state.get("sweater_pick_asks", 0))
        interrupt_id = f"sweater_pick_{asks}"
        reply = ctx.resume_inputs.get(interrupt_id)
        if reply is None:
            lines = []
            for c in options.concepts:
                v = verdicts.get(c.concept_id)
                score = f" (Frost: {v.ugliness}/10, {v.comment})" if v else ""
                lines.append(f"{c.concept_id}) {c.title}: {c.description}{score}")
            yield RequestInput(
                interrupt_id=interrupt_id,
                message=("Pick your sweater (reply a, b, c or cancel). Then I'll make 1 image.\n"
                         + "\n".join(lines) + f"\nFrost's favourite: {judging.favourite}. "
                         "Reply with concept_id a, b or c, or cancel."),
                # No response_schema on purpose: adk web sends free text, which a schema would
                # reject before this node sees it. _parse_reply validates instead.
                payload={"options": options.model_dump(), "favourite": judging.favourite,
                         "verdicts": [v.model_dump() for v in judging.verdicts]},
            )
            return
        selection = _parse_reply(reply)
        if selection is None or not selection.is_allowed(options):
            if asks >= 2:  # bounded: three tries, then stop for free
                yield Event(message="No valid choice received, so nothing was generated.", route="cancel")
                return
            yield Event(state={"sweater_pick_asks": asks + 1},
                        message="That isn't one of the three options. Please choose a, b, c or cancel.")
            yield RequestInput(
                interrupt_id=f"sweater_pick_{asks + 1}",
                message="Reply with concept_id a, b or c, or cancel.",
                payload={"options": options.model_dump()},
            )
            return
        if selection.cancel:
            yield Event(message="Cancelled. Nothing was generated or spent.", route="cancel")
            return
        chosen = next(c for c in options.concepts if c.concept_id == selection.concept_id)
        form = ctx.state["sweater_form"]
        yield Event(output=chosen.model_dump_json(), route="selected", state={
            "sweater_choice": chosen.model_dump(),
            "sweater_wearer_text": (PHOTO_WEARER if form["wearer"] == "your star"
                                    else WEARERS.get(form["wearer"], form["wearer"])),
            "sweater_knit_text": KNITS.get(form["style"], form["style"]),
            "sweater_score": verdicts[chosen.concept_id].ugliness if chosen.concept_id in verdicts else None,
        })

    art_director = make_agent(
        f"{p}_art_director", role="art_director", model_for=model_for,
        output_schema=CreativeBrief, output_key="sweater_brief",
        instruction=(
            "You are Stitch, the art director. Turn the chosen sweater concept in the user message "
            "into an image brief for a PUMA holiday fashion-campaign photo: the sweater worn by "
            "{sweater_wearer_text}, made of {sweater_knit_text}, every silly detail described as a "
            "real knitted or sewn object (yarn colours, stitches, pom-poms, loose ends). Shoot it "
            "like a 1990s fashion-magazine cover: the wearer posing proudly with attitude on a "
            "seamless backdrop of one saturated colour that clashes with the sweater, hard direct "
            "flash, a crisp graphic shadow, 50mm lens at eye level, the whole sweater visible. "
            "Funny and bold, not cosy: no fireplace, tree or bokeh. aspect_ratio 4:5."
            + director_rules(CARD_FRAMING)
        ),
    )

    @node(name=f"{p}_finish")
    async def finish(ctx: Context, node_input: Any):
        brief = as_model(node_input, CreativeBrief)
        chosen = Concept.model_validate(ctx.state["sweater_choice"])
        try:
            ref = await generate_artwork(ctx, brief, slot="sweater", challenge_id=CHALLENGE,
                                         references=await load_references(ctx, CHALLENGE, PHOTO_SLOTS))
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        art = await ctx.load_artifact(ref.filename, version=ref.version)
        png = render_card(art.inline_data.data, CardSpec(
            title=chosen.title, subtitle=f"Ugly Sweater Championship - worn by {ctx.state['sweater_form']['wearer']}",
            body=chosen.description,
            badge=f"UGLINESS {ctx.state['sweater_score']}/10" if ctx.state.get("sweater_score") else "",
            kicker="Ugly Sweater",
        ))
        card = await save_output(ctx, CHALLENGE, "card.png", png, "image/png")
        score = ctx.state.get("sweater_score")
        motion = await save_motion(ctx, CHALLENGE, "score-stamp.gif", lambda: stamp_gif(
            art.inline_data.data, f"UGLINESS {score}/10" if score else "UGLY!"))
        version = card.version
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=chosen.title,
            description=chosen.description,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[*motion, ref], image_operations_used=1,
        )
        yield Event(message=f"Your sweater '{chosen.title}' is ready.\nSaved to {describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": tuple(designers)}),
            (tuple(designers), join, collect, judge, pick),
            (pick, {"selected": art_director}),  # "cancel" ends the run for free
            (art_director, finish),
        ],
    )
