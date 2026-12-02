"""PUMA Legends: Holiday Edition. Parallel fan-out + JoinNode.

profile -> character director -> (portrait | stats | lore) -> join -> render card

One image. Pick an archetype like the Spreadsheet Elf or Supply Chain Sorcerer (or let it
surprise you). Every card gets a random rarity (Common to Mythic) with its own frame, an art
style and a season, so no two cards look alike. Attach a photo of yourself, a pet or a toy
and they become the star of the card. Stats are fantasy attributes only, never a review.
"""
from __future__ import annotations

import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field

from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_output
from ..render import placeholder_art
from ..styles import ART_STYLES, SEASONS, SURPRISE, pick, rng_for, style_prompt
from ..schemas.contracts import (ArtifactReference, CharacterBrief, CreationResult,
                                 CreativeBrief, Lore, PortraitResult, Stats)
from ..art_direction import CARD_FRAMING
from ..cards import binder
from ..cards.fx import holo_for, render_record, reveal_gif
from ..cards.game import balance_stats, house_for
from ..photos import PLACE, SIDEKICK, STAR, extract_photos, has, load_references, save_photos, state_key
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "holiday_legends"
PHOTO_SLOTS = [STAR, SIDEKICK, PLACE]  # star of the card, a pet riding along, the setting


ARCHETYPES = {
    "spreadsheet elf": "+100 financial forecasting, pivots tables at sleigh speed",
    "supply chain sorcerer": "teleports shipments across continents with a flick of a scarf",
    "ai architect": "summons autonomous agents from a glowing laptop",
    "marketing menace": "turns anything, even a snowflake, into a campaign",
    "retail reindeer": "infinite customer-service stamina, never drops a gift box",
    "design wizard": "sketches sneakers in mid-air with a light pen",
    "it help-desk hero": "turns things off and on again, including the northern lights",
    "hr snow angel": "spreads good vibes and remembers every birthday",
    "sales sleigh-driver": "closes deals at 300 km/h across the night sky",
    "ice sprinter": "a blur on frozen tracks, frost trailing from their spikes",
    "sleigh goalkeeper": "guards a goal made of candy canes, gloves like oven mitts",
    "snowboard wizard": "rides a glowing board, casts aurora spells mid-air",
}
RARITIES = [("Common", 40), ("Rare", 30), ("Epic", 17), ("Legendary", 10), ("Mythic", 3)]


LEGEND_NAMES = ["Aurora Dash", "Tinsel Turbo", "Comet Kowalski", "Holly Sprint", "Blitzen Byte",
                "Juniper Jet", "Nova Noel", "Ember Evergreen", "Pixel Prancer", "Sterling Snow"]


class LegendsForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(default="", max_length=40)  # empty: a surprise legend name
    archetype: str = Field(default=SURPRISE, max_length=80)
    department: str = Field(default="", max_length=60)  # for team collections
    traits: list[str] = Field(default_factory=lambda: ["cheerful", "fast"], max_length=5)
    art_style: str = Field(default=SURPRISE, max_length=80)
    season: str = Field(default=SURPRISE, max_length=80)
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
        rnd = rng_for(ctx.session.id, "legends")
        display_name = form.display_name.strip() or rng_for(ctx.session.id, "name").choice(LEGEND_NAMES)
        form = form.model_copy(update={
            "display_name": display_name,
            "archetype": pick(form.archetype, ARCHETYPES, rnd),
            "art_style": pick(form.art_style, ART_STYLES, rnd),
            "season": pick(form.season, SEASONS, rnd),
        })
        rarity = rnd.choices([r for r, _ in RARITIES], weights=[w for _, w in RARITIES])[0]
        state = {"legends_form": form.model_dump(), "legends_rarity": rarity}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        used = {"star": "starring your photo", "sidekick": "with your sidekick",
                "place": "set in your place"}
        extra = ", ".join(used[r] for r in used if r in photos)
        yield Event(message=(f"Drawing a {rarity} card: {form.archetype}, {form.art_style} style, "
                             f"{form.season}." + (f" Composing your photos: {extra}." if extra else "")),
                    state=state)
        brief_in = {**form.model_dump(), "archetype_flavour": ARCHETYPES.get(form.archetype, ""),
                    "season_flavour": SEASONS.get(form.season, form.season),
                    "has_photo_star": "star" in photos, "has_photo_sidekick": "sidekick" in photos,
                    "has_photo_place": "place" in photos}
        yield Event(output=json.dumps(brief_in), route="ok")

    director = make_agent(
        f"{p}_character_director", role="character_designer", model_for=model_for,
        output_schema=CharacterBrief, output_key="character_brief",
        instruction=(
            "You are Jingle, creative director of the Holiday Legends workshop. From the form "
            "(JSON in the user message) design a playful fictional winter-sports legend: keep "
            "display_name exactly as given, keep the archetype, up to five traits, a vivid "
            "appearance description and a signature move that riffs on the archetype's special "
            "ability. Think elite athlete meets holiday elf: a sleek winter sports kit in two or "
            "three bold colours plus one festive detail (knitted hat, ear muffs, scarf), caught "
            "MID-ACTION (sprinting, leaping, sliding, spinning), with one prop that jokes about "
            "their department if given. Name concrete garments, colours and materials, and the "
            "setting: a stadium, track, slope or rooftop that fits the season. If has_photo_star is true, the star is the person, pet or "
            "toy in an attached photo: describe their outfit and pose, never their body, age or "
            "other personal traits. If has_photo_sidekick is true, a pet, toy or mascot from "
            "another photo appears beside them: give it a matching festive accessory and a pose. "
            "If has_photo_place is true, the setting is the photographed place (an office, a "
            "street, a home) dressed for the season instead of a stadium."
        ),
    )

    @node(name=f"{p}_portrait")
    async def portrait(ctx: Context, node_input: Any) -> dict:
        brief = as_model(node_input, CharacterBrief)
        form = ctx.state["legends_form"]
        refs = await load_references(ctx, CHALLENGE, PHOTO_SLOTS)
        star = ""
        if has(ctx.state, CHALLENGE, "star"):
            star += (f"The star is the subject of Image {refs.index_of('The STAR')}: keep their face "
                     "and likeness clearly recognisable, stylised in the art style, dressed and "
                     "posed as described. ")
        if has(ctx.state, CHALLENGE, "sidekick"):
            star += (f"The sidekick from Image {refs.index_of('The SIDEKICK')} is in the shot "
                     "beside the legend, in the same art style. ")
        if has(ctx.state, CHALLENGE, "place"):
            star += (f"The setting is the place in Image {refs.index_of('The PLACE')}, "
                     "recognisable but dressed for the holiday. ")
        art = CreativeBrief(
            title=brief.display_name,
            description=brief.archetype,
            image_prompt=(
                f"A collectible trading-card image for a playful PUMA holiday sports game. {star}"
                f"The legend: {brief.appearance} Captured mid-move, performing their signature "
                f"move: {brief.signature_move}. Seasonal setting: "
                f"{SEASONS.get(form['season'], form['season'])}. Rendered as "
                f"{style_prompt(form['art_style'])}. Full body visible, dynamic diagonal pose, room "
                f"above the head. {CARD_FRAMING}"
            )[:2000],
            color_palette=["festive"],
            visual_style=form["art_style"][:120],
            aspect_ratio="4:5",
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

    stats = make_agent(
        f"{p}_stats", role="copywriter", model_for=model_for, output_schema=Stats,
        instruction=(
            "You are Tinsel, the card statistician. From the character brief in the user message, "
            "invent playful fantasy card stats from 1 to 99 and one special ability. These are "
            "fictional game attributes only."
        ),
    )
    lore = make_agent(
        f"{p}_lore", role="copywriter", model_for=model_for, output_schema=Lore,
        instruction=(
            "You are Tinsel, the copywriter. From the character brief in the user message, write a "
            "short card title, a two-sentence fictional origin story and a catchphrase."
        ),
    )
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_assemble")
    async def assemble(ctx: Context, node_input: dict[str, Any]):
        portrait_r = as_model(node_input[f"{p}_portrait"], PortraitResult)
        stats_r = as_model(node_input[f"{p}_stats"], Stats)
        lore_r = as_model(node_input[f"{p}_lore"], Lore)
        brief = as_model(ctx.state["character_brief"], CharacterBrief)
        # The employee's chosen name is authoritative, whatever the model wrote.
        display_name = ctx.state["legends_form"]["display_name"]
        rarity = ctx.state.get("legends_rarity", "Rare")

        art = await ctx.load_artifact(portrait_r.artwork.filename, version=portrait_r.artwork.version)
        if art is None or art.inline_data is None:
            raise RuntimeError("portrait artifact missing")
        # The card game: house from the archetype, stats rescaled to the rarity's budget, and
        # the card registered in your binder as a tradeable card file (forever_festive/cards).
        form = ctx.state["legends_form"]
        house = house_for(brief.archetype)
        card_id = binder.new_id(ctx.session.id[:10])
        record = binder.mint(
            card_id=card_id, name=display_name, title=lore_r.card_title, archetype=brief.archetype,
            department=form.get("department", ""), house=house, rarity=rarity,
            stats=balance_stats({"festive_spirit": stats_r.festive_spirit,
                                 "sleigh_speed": stats_r.sleigh_speed,
                                 "gift_wrapping": stats_r.gift_wrapping,
                                 "snowball_aim": stats_r.snowball_accuracy}, rarity, house, card_id),
            special=stats_r.special_ability, catchphrase=lore_r.catchphrase,
            origin=lore_r.origin_story, art_style=form.get("art_style", ""),
            season=form.get("season", ""),
        )
        png = render_record(art.inline_data.data, record)
        record = binder.add_card(record, png, holo=holo_for(png, rarity),
                                 reveal=reveal_gif(png, rarity), source="holiday legends")
        card = await save_output(ctx, CHALLENGE, "card.png", binder.card_file(card_id).read_bytes(),
                                 "image/png")
        holo = await save_output(ctx, CHALLENGE, "card-holo.gif",
                                 binder.card_file(card_id, "holo").read_bytes(), "image/gif")
        await save_output(ctx, CHALLENGE, "card-reveal.gif",
                          binder.card_file(card_id, "reveal").read_bytes(), "image/gif")
        version = card.version
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=display_name,
            description=lore_r.origin_story,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[holo, portrait_r.artwork], image_operations_used=1,
        )
        yield Event(message=f"Your {rarity} Holiday Legends card for {display_name} ({house} House) is ready and in your binder.\nSaved to {describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": director}),  # "invalid" has no edge: the run ends, nothing spent
            (director, (portrait, stats, lore), join, assemble),
        ],
    )
