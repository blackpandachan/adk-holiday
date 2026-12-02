"""Card Pack: open a pack of three Holiday Legends cards into your binder.

intake (rolls rarities, houses, archetypes) -> pack writer (ONE text call writes all three)
    -> (portrait 1 | portrait 2 | portrait 3) in parallel -> join -> assemble

Three images (about 10 cents). The third card is always Rare or better. The daily pack is
seeded by the date and your collector name, and can be opened once a day; a booster is
random and can be opened any time. Stats come from the game rules (rarity budget, house
lean), not from the model, so packs are fair. Every card lands in your binder as a PNG
that carries its own card data, ready to trade.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel, ConfigDict, Field

from ..art_direction import CARD_FRAMING
from ..cards import binder
from ..cards.fx import holo_for, pack_gif, render_record, reveal_gif
from ..cards.game import HOUSES, house_for, roll_rarity, balance_stats
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_output
from ..render import placeholder_art
from ..schemas.contracts import CreationResult, CreativeBrief, LlmOutput
from ..styles import ART_STYLES, SEASONS, SURPRISE, pick, rng_for, style_prompt
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form
from .holiday_legends import ARCHETYPES, LEGEND_NAMES

CHALLENGE = "card_pack"
SLOTS = 3
MORE_NAMES = ["Glacier Grace", "Rocket Rudi", "Marzipan Max", "Twinkle Tano", "Flurry Fatima",
              "Sprocket Sven", "Cinnamon Cruz", "Polar Priya", "Gumdrop Gus", "Velvet Vik",
              "Sleet Santos", "Holly Hanami", "Kettle Kofi", "Frost Freya", "Jolly Jules"]


class PackForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pack: Literal["daily", "booster"] = "daily"
    collector: str = Field(default="", max_length=30)  # your collector name (saved)
    department: str = Field(default="", max_length=60)
    art_style: str = Field(default=SURPRISE, max_length=80)
    season: str = Field(default=SURPRISE, max_length=80)
    description: str = Field(default="", max_length=500)  # adk web free text: ignored


class SlotScript(LlmOutput):
    appearance: str = Field(max_length=400)
    signature_move: str = Field(max_length=120)
    card_title: str = Field(max_length=60)
    origin_story: str = Field(max_length=300)
    catchphrase: str = Field(max_length=90)
    special_ability: str = Field(max_length=100)
    festive_spirit: int = Field(ge=1, le=99)
    sleigh_speed: int = Field(ge=1, le=99)
    gift_wrapping: int = Field(ge=1, le=99)
    snowball_aim: int = Field(ge=1, le=99)


class PackScript(LlmOutput):
    cards: list[SlotScript] = Field(min_length=SLOTS, max_length=SLOTS)


def roll_pack(seed_rnd, form: PackForm) -> list[dict]:
    archetypes = seed_rnd.sample(sorted(ARCHETYPES), SLOTS)
    names = seed_rnd.sample(LEGEND_NAMES + MORE_NAMES, SLOTS)
    season = pick(form.season, SEASONS, seed_rnd)
    slots = []
    for i in range(SLOTS):
        rarity = roll_rarity(seed_rnd, "Rare" if i == SLOTS - 1 else "Common")
        slots.append({
            "slot": i, "name": names[i], "archetype": archetypes[i],
            "archetype_flavour": ARCHETYPES[archetypes[i]], "house": house_for(archetypes[i]),
            "rarity": rarity, "art_style": pick(form.art_style, ART_STYLES, seed_rnd),
            "season": season, "department": form.department,
        })
    return slots


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, PackForm)
        except ValueError as e:
            yield Event(message=f"{e} Try {{\"pack\": \"daily\"}} or {{\"pack\": \"booster\"}}. "
                                "Nothing was spent.", route="invalid")
            return
        if form.collector.strip():
            binder.set_collector(form.collector)
        who = binder.collector()
        if form.pack == "daily":
            if binder.daily_claimed():
                yield Event(message="Today's free-roll pack is already open. Come back tomorrow, or "
                                    "open a booster pack ({\"pack\": \"booster\"}). Nothing was spent.",
                            route="invalid")
                return
            rnd = rng_for(f"daily/{binder.today()}/{who}", "pack")
        else:
            rnd = rng_for(ctx.session.id, "pack")
        slots = roll_pack(rnd, form)
        lineup = ", ".join(f"{s['rarity']} {HOUSES[s['house']]['glyph']}" for s in slots)
        yield Event(message=f"Tearing open a {form.pack} pack for {who}: {lineup}. "
                            "Making 3 portraits (about 10 cents).",
                    state={"pack_slots": slots, "pack_kind": form.pack})
        yield Event(output=json.dumps({"cards": [{k: v for k, v in s.items() if k != "slot"}
                                                 for s in slots]}), route="ok")

    writer = make_agent(
        f"{p}_pack_writer", role="character_designer", model_for=model_for,
        output_schema=PackScript, output_key="pack_script",
        instruction=(
            "You are Jingle, who writes the Holiday Legends trading cards. The user message lists "
            "three cards already rolled (name, archetype, house, rarity, art style, season). For "
            "EACH, in the same order, write: a vivid appearance (an elite winter athlete meets "
            "holiday elf: a sleek sports kit in two or three bold colours plus one festive detail, "
            "caught mid-action, one prop that jokes about the archetype; name garments, colours, "
            "materials and a stadium, track, slope or rooftop setting); a signature move riffing "
            "on the archetype flavour; a short card title like 'The Pivot-Table Pirouette'; a "
            "two-sentence origin story; a catchphrase; a special ability; and four stats from 1 "
            "to 99 showing what they're best at (the game rescales them). Rarer cards sound more "
            "legendary. Fictional, playful, office-safe. Never describe body type or age."
        ),
    )

    def make_portrait(i: int):
        @node(name=f"{p}_portrait_{i + 1}")
        async def portrait(ctx: Context, node_input: Any) -> dict:
            script = as_model(ctx.state["pack_script"], PackScript).cards[i]
            slot = ctx.state["pack_slots"][i]
            art = CreativeBrief(
                title=slot["name"], description=slot["archetype"],
                image_prompt=(
                    "A collectible trading-card image for a playful PUMA holiday sports game. "
                    f"The legend: {script.appearance} Captured mid-move, performing their signature "
                    f"move: {script.signature_move}. Seasonal setting: "
                    f"{SEASONS.get(slot['season'], slot['season'])}. Rendered as "
                    f"{style_prompt(slot['art_style'])}. Full body visible, dynamic diagonal pose, "
                    f"room above the head. {CARD_FRAMING}"
                )[:2000],
                color_palette=["festive"], visual_style=slot["art_style"][:120], aspect_ratio="4:5",
            )
            try:
                ref = await generate_artwork(ctx, art, slot=f"portrait-{i + 1}", challenge_id=CHALLENGE)
                return {"slot": i, "artwork": ref.model_dump(), "fallback": None}
            except FriendlyStop as e:  # a drawn avatar keeps the pack whole
                png = placeholder_art(slot["name"])
                ref = await save_output(ctx, CHALLENGE, f"portrait-{i + 1}-fallback.png", png, "image/png")
                return {"slot": i, "artwork": ref.model_dump(), "fallback": str(e)[:200]}
        return portrait

    portraits = [make_portrait(i) for i in range(SLOTS)]
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_assemble")
    async def assemble(ctx: Context, node_input: dict[str, Any]):
        script = as_model(ctx.state["pack_script"], PackScript)
        slots = ctx.state["pack_slots"]
        made, faces, refs = [], [], []
        for i, slot in enumerate(slots):
            got = node_input[f"{p}_portrait_{i + 1}"]
            art = await ctx.load_artifact(got["artwork"]["filename"], version=got["artwork"]["version"])
            s = script.cards[i]
            card_id = binder.new_id(f"{ctx.session.id[:8]}{i}")
            card = binder.mint(
                card_id=card_id, name=slot["name"], title=s.card_title, archetype=slot["archetype"],
                department=slot["department"], house=slot["house"], rarity=slot["rarity"],
                stats=balance_stats(s.model_dump(include={"festive_spirit", "sleigh_speed",
                                                          "gift_wrapping", "snowball_aim"}),
                                    slot["rarity"], slot["house"], card_id),
                special=s.special_ability, catchphrase=s.catchphrase, origin=s.origin_story,
                art_style=slot["art_style"], season=slot["season"],
            )
            png = render_record(art.inline_data.data, card)
            card = binder.add_card(card, png, holo=holo_for(png, card.rarity),
                                   reveal=reveal_gif(png, card.rarity), source=f"{ctx.state['pack_kind']} pack")
            refs.append(await save_output(ctx, CHALLENGE, f"card-{i + 1}.png",
                                          binder.card_file(card.card_id).read_bytes(), "image/png"))
            faces.append((png, card.rarity))
            made.append(card)
        gif = await save_output(ctx, CHALLENGE, "pack.gif", pack_gif(faces), "image/gif")
        if ctx.state.get("pack_kind") == "daily":
            binder.claim_daily()
        best = max(made, key=lambda c: ["Common", "Rare", "Epic", "Legendary", "Mythic"].index(c.rarity))
        lines = "\n".join(f"- {c.rarity} {c.name}, {c.archetype.title()} ({c.house} House, power {c.power()})"
                          for c in made)
        yield Event(message=f"Pack opened! Pull of the pack: {best.rarity} {best.name}.\n{lines}\n"
                            f"All three are in your binder. Saved to {describe_saved(CHALLENGE, ctx.session.id, gif)}",
                    state={"pack_cards": [c.card_id for c in made]})
        yield Event(output=CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE,
            title=f"{best.rarity} pull: {best.name}", description=lines[:500],
            artwork=gif, extra_artifacts=refs, image_operations_used=SLOTS,
        ).model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": writer}),  # "invalid" ends the run: nothing spent
            (writer, tuple(portraits), join, assemble),
        ],
    )
