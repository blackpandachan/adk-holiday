"""03 Holiday Legends: parallel fan-out + JoinNode.

profile -> character director -> (portrait | stats | lore) -> join -> render card

One image credit. Stats are fantasy attributes, never an assessment of the employee.
Portrait upload is off (D09); the portrait is a synthetic avatar from the brief.
"""
from __future__ import annotations

from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field

from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_output
from ..render import CardSpec, placeholder_art, render_card
from ..schemas.contracts import (ArtifactReference, CharacterBrief, CreationResult,
                                 CreativeBrief, Lore, PortraitResult, Stats)
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "holiday_legends"


class LegendsForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(default="Guest Legend", min_length=1, max_length=40)
    archetype: str = Field(default="Snowfield Sprinter", max_length=80)
    traits: list[str] = Field(default_factory=lambda: ["cheerful", "fast"], max_length=5)
    description: str = Field(default="", max_length=500)


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name  # node-name prefix keeps names unique when nested under the root router

    def intake(node_input: Any):
        try:
            form = parse_form(node_input, LegendsForm)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was generated and no credits were used.", route="invalid")
            return
        yield Event(output=form.model_dump_json(), state={"legends_form": form.model_dump()}, route="ok")

    director = make_agent(
        f"{p}_character_director", role="character_designer", model_for=model_for,
        output_schema=CharacterBrief, output_key="character_brief",
        instruction=(
            "You are Jingle, creative director of the Holiday Legends workshop. From the employee's "
            "form (JSON in the user message) design a playful fictional winter-sports legend: keep "
            "display_name exactly as given, keep the archetype, up to five traits, a vivid "
            "appearance description (outfit, silhouette, colours, pose) and a signature move."
        ),
    )

    @node(name=f"{p}_portrait")
    async def portrait(ctx: Context, node_input: Any) -> dict:
        brief = as_model(node_input, CharacterBrief)
        art = CreativeBrief(
            title=brief.display_name,
            description=brief.archetype,
            image_prompt=(
                "Collectible trading card character art, full body, dynamic action pose, "
                f"fictional winter sports athlete: {brief.appearance}. Signature move: "
                f"{brief.signature_move}. Festive editorial sports photography style, deep red, "
                "charcoal, ivory and gold palette, snowy stadium background, dramatic rim light. "
                "No text, no letters, no logos, no watermarks."
            ),
            color_palette=["deep red", "charcoal", "ivory", "gold"],
            visual_style="sports editorial",
            aspect_ratio="1:1",
        )
        try:
            ref = await generate_artwork(ctx, art, slot="portrait", challenge_id=CHALLENGE)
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

        art = await ctx.load_artifact(portrait_r.artwork.filename, version=portrait_r.artwork.version)
        if art is None or art.inline_data is None:
            raise RuntimeError("portrait artifact missing")
        png = render_card(art.inline_data.data, CardSpec(
            title=display_name,
            subtitle=f"{lore_r.card_title} - {brief.archetype}",
            body=f"{lore_r.origin_story} \"{lore_r.catchphrase}\"",
            stats=[("Festive spirit", stats_r.festive_spirit), ("Sleigh speed", stats_r.sleigh_speed),
                   ("Gift wrapping", stats_r.gift_wrapping), ("Snowball aim", stats_r.snowball_accuracy)],
            footer=f"Special: {stats_r.special_ability}",
        ))
        card = await save_output(ctx, CHALLENGE, "card.png", png, "image/png")
        version = card.version
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=display_name,
            description=lore_r.origin_story,
            artwork=ArtifactReference(filename="card.png", version=version, mime_type="image/png"),
            extra_artifacts=[portrait_r.artwork], image_operations_used=1,
        )
        yield Event(message=f"Your Holiday Legends card for {display_name} is ready.\nSaved to {describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": director}),  # "invalid" has no edge: the run ends, nothing spent
            (director, (portrait, stats, lore), join, assemble),
        ],
    )
