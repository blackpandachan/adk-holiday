"""Make Your Own Card: a five-question quiz becomes a one-of-a-kind playable card.

intake (quiz -> house, ability, rarity, rating) -> character director -> (portrait | lore)
    -> join -> assemble

One image. Three quiz answers vote for your House, your signature move picks the Ability and
your spirit animal is the star (or attach a photo of yourself, a pet or a toy and they become
the star, with the spirit animal riding along). Rarity and Rating are rolled by plain Python
so nobody can quiz their way to a Mythic, but about 1 in 25 cards gets a lucky god roll (+10
Rating, printed in Prism). The card goes straight into your binder and plays in Snowball
Showdown like any set card.
"""
from __future__ import annotations

import json
import random
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel, ConfigDict, Field

from ..cards import binder
from ..cards.art import HOUSE_LIGHT, SET_LOOK
from ..cards.fx import holo_for, reveal_gif
from ..cards.game import HOUSES, QUIZ, quiz_result
from ..cards.sets import ABILITIES
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_output
from ..photos import PLACE, SIDEKICK, STAR, extract_photos, has, load_references, save_photos, state_key
from ..render import placeholder_art
from ..schemas.contracts import (ArtifactReference, CharacterBrief, CreationResult, CreativeBrief,
                                 Lore, PortraitResult)
from ..styles import ART_STYLES, SURPRISE, style_prompt
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "holiday_legends"
PHOTO_SLOTS = [STAR, SIDEKICK, PLACE]  # star of the card, a pet riding along, the setting
SET_STYLE = "series look"  # the painterly look every set card shares

LEGEND_NAMES = ["Aurora Dash", "Tinsel Turbo", "Comet Kowalski", "Holly Sprint", "Blitzen Byte",
                "Juniper Jet", "Nova Noel", "Ember Evergreen", "Pixel Prancer", "Sterling Snow",
                "Flurry Fatima", "Rocket Rudi", "Marzipan Max", "Polar Priya", "Gumdrop Gus"]
QUIZ_KEYS = [q["key"] for q in QUIZ]


class LegendsForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(default="", max_length=40)  # empty: a surprise name
    department: str = Field(default="", max_length=60)
    q_snow_day: str = Field(default=SURPRISE, max_length=60)
    q_drink: str = Field(default=SURPRISE, max_length=60)
    q_role: str = Field(default=SURPRISE, max_length=60)
    q_move: str = Field(default=SURPRISE, max_length=60)
    q_spirit: str = Field(default=SURPRISE, max_length=60)
    art_style: str = Field(default=SET_STYLE, max_length=80)
    description: str = Field(default="", max_length=500)


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name  # node-name prefix keeps names unique when nested under the root router

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, LegendsForm)
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was generated or spent.", route="invalid")
            return
        rnd = random.Random(f"quiz/{ctx.session.id}")
        answers = {k: getattr(form, k) for k in QUIZ_KEYS}
        for q in QUIZ:  # "surprise" (or anything unknown) answers itself
            if answers[q["key"]] not in q["options"]:
                answers[q["key"]] = rnd.choice(sorted(q["options"]))
        result = quiz_result(answers, rnd)
        display_name = form.display_name.strip() or rnd.choice(LEGEND_NAMES)
        style = form.art_style
        if style == SURPRISE:
            style = rnd.choice([SET_STYLE, *sorted(ART_STYLES)])
        form = form.model_copy(update={"display_name": display_name, "art_style": style, **answers})
        state = {"legends_form": form.model_dump(), "legends_quiz": result}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        ab = ABILITIES[result["ability"]]
        h = HOUSES[result["house"]]
        yield Event(
            message=(f"Quiz scored! {h['glyph']} {result['house']} House ({h['motto'].lower()}), ability "
                     f"{ab['name']} ({ab['text']}), spirit animal {result['spirit']}. The workshop rolled "
                     f"a {result['rarity']} with Rating {result['rating']}"
                     + (": a LUCKY god roll, +10 Rating and a Prism print!" if result["lucky"] else ".")
                     + (" Composing your photos." if photos else "")),
            state=state)
        brief_in = {
            "display_name": display_name, "department": form.department, "spirit_animal": result["spirit"],
            "house": result["house"], "house_style": h["style"], "house_light": HOUSE_LIGHT[result["house"]],
            "ability": f"{ab['name']}: {ab['text']}", "rarity": result["rarity"], "lucky": result["lucky"],
            "quiz_answers": {q["question"]: answers[q["key"]] for q in QUIZ},
            "has_photo_star": "star" in photos, "has_photo_sidekick": "sidekick" in photos,
            "has_photo_place": "place" in photos,
        }
        yield Event(output=json.dumps(brief_in), route="ok")

    director = make_agent(
        f"{p}_character_director", role="character_designer", model_for=model_for,
        output_schema=CharacterBrief, output_key="character_brief",
        instruction=(
            "You are Jingle, creative director of the Creatures of the North Pole card set. From "
            "the quiz result (JSON in the user message) design one playful, majestic card "
            "character. Keep display_name exactly as given; archetype is a short species line "
            "like 'Turbo Reindeer' built from the spirit animal; up to five traits from the quiz "
            "answers. By default the star IS the spirit animal: a festive, majestic creature "
            "wearing real sports and holiday gear that shows off its house and its ability (a "
            "Blizzard thrower gets a giant snowball, a Hot Cocoa healer a steaming thermos), "
            "caught mid-action in a stadium, slope, rink or snowy rooftop. Name garments, "
            "colours and materials. If has_photo_star is true, the star is the person, pet or toy "
            "in an attached photo instead, in that gear, with the spirit animal at their side: "
            "describe outfit and pose, never their body, age or other personal traits. If "
            "has_photo_sidekick is true, a pet, toy or mascot from another photo appears too. If "
            "has_photo_place is true, the setting is the photographed place dressed for the "
            "holidays. Rarer and lucky cards sound more legendary. Office-safe."
        ),
    )

    @node(name=f"{p}_portrait")
    async def portrait(ctx: Context, node_input: Any) -> dict:
        brief = as_model(node_input, CharacterBrief)
        form, quiz = ctx.state["legends_form"], ctx.state["legends_quiz"]
        refs = await load_references(ctx, CHALLENGE, PHOTO_SLOTS)
        star = ""
        if has(ctx.state, CHALLENGE, "star"):
            star += (f"The star is the subject of Image {refs.index_of('The STAR')}: keep their face "
                     "and likeness clearly recognisable, stylised in the art style, dressed and "
                     f"posed as described, with {quiz['spirit']} beside them. ")
        if has(ctx.state, CHALLENGE, "sidekick"):
            star += (f"The sidekick from Image {refs.index_of('The SIDEKICK')} is in the shot "
                     "too, in the same art style. ")
        if has(ctx.state, CHALLENGE, "place"):
            star += (f"The setting is the place in Image {refs.index_of('The PLACE')}, "
                     "recognisable but dressed for the holiday. ")
        look = (SET_LOOK if form["art_style"] == SET_STYLE
                else f"Collectible trading-card art rendered as {style_prompt(form['art_style'])}.")
        art = CreativeBrief(
            title=brief.display_name, description=brief.archetype,
            image_prompt=(f"{look} {star}The card's hero: {brief.appearance} Signature move: "
                          f"{brief.signature_move}. Lit with {HOUSE_LIGHT[quiz['house']]}. Full body "
                          "visible, dynamic diagonal pose, room above the head. No text.")[:2000],
            color_palette=["festive"], visual_style=form["art_style"][:120], aspect_ratio="4:5",
        )
        try:
            ref = await generate_artwork(ctx, art, slot="portrait", challenge_id=CHALLENGE,
                                         references=refs)
        except FriendlyStop as e:
            # Controlled fallback (workflows/03): a locally drawn avatar, never a silent retry.
            png = placeholder_art(brief.display_name)
            ref = await save_output(ctx, CHALLENGE, "portrait-fallback.png", png, "image/png")
            return PortraitResult(artwork=ref, status="fallback",
                                  fallback_reason=str(e)[:200]).model_dump()
        return PortraitResult(artwork=ref).model_dump()

    lore = make_agent(
        f"{p}_lore", role="copywriter", model_for=model_for, output_schema=Lore,
        instruction=(
            "You are Tinsel, the copywriter for the Creatures of the North Pole cards. From the "
            "character brief in the user message, write a short card title like 'The Pivot-Table "
            "Pirouette', a fictional origin story of at most two short sentences (under 280 "
            "characters) and a catchphrase. Playful and office-safe."
        ),
    )
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_assemble")
    async def assemble(ctx: Context, node_input: dict[str, Any]):
        portrait_r = as_model(node_input[f"{p}_portrait"], PortraitResult)
        lore_r = as_model(node_input[f"{p}_lore"], Lore)
        brief = as_model(ctx.state["character_brief"], CharacterBrief)
        form, quiz = ctx.state["legends_form"], ctx.state["legends_quiz"]
        art = await ctx.load_artifact(portrait_r.artwork.filename, version=portrait_r.artwork.version)
        if art is None or art.inline_data is None:
            raise RuntimeError("portrait artifact missing")
        card_id = binder.new_id()
        grade = random.Random(f"grade/{ctx.session.id}").choice([8, 9, 9, 10])
        record = binder.mint(
            card_id=card_id, legend_id="custom", no=0, name=form["display_name"][:40],
            species=brief.archetype[:60], house=quiz["house"], rarity=quiz["rarity"],
            base_rating=quiz["rating"], variant="prism" if quiz["lucky"] else "normal", grade=grade,
            ability=quiz["ability"], flavour=lore_r.origin_story[:300], title=lore_r.card_title[:80],
            department=form.get("department", "")[:60], art=f"custom:{card_id}", lucky=quiz["lucky"],
        )
        record = binder.add_card(record, source="custom card", art=art.inline_data.data)
        png = binder.card_file(card_id).read_bytes()
        card = await save_output(ctx, CHALLENGE, "card.png", png, "image/png")
        holo = await save_output(ctx, CHALLENGE, "card-holo.gif", holo_for(png, record.variant), "image/gif")
        await save_output(ctx, CHALLENGE, "card-reveal.gif", reveal_gif(png, record.rarity, record.variant),
                          "image/gif")
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=record.name,
            description=lore_r.origin_story,
            artwork=ArtifactReference(filename="card.png", version=card.version, mime_type="image/png"),
            extra_artifacts=[holo, portrait_r.artwork], image_operations_used=1,
        )
        yield Event(message=(f"Your {'LUCKY Prism ' if record.lucky else ''}{record.rarity} card "
                             f"{record.name}, {record.species} ({record.house} House, Rating "
                             f"{record.rating}), is in your binder and ready to battle.\nSaved to "
                             f"{describe_saved(CHALLENGE, ctx.session.id, card)}"),
                    state={"legends_card_id": card_id})
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": director}),  # "invalid" has no edge: the run ends, nothing spent
            (director, (portrait, lore), join, assemble),
        ],
    )
