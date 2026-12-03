"""Card Pack: open a five-card pack of Creatures of the North Pole into your binder.

intake (spends a ticket, rolls the pack) -> (printer 1 | ... | printer 5) -> join -> assemble
    -> announcer -> finish

Opening a pack costs one ticket and, almost always, nothing else: every creature in the set has
shared base art (cards/assets/legends), so a card is printed locally. The only paid image is an
Alt Art pull (Legendary or better, about 1 pack in 12), which paints one one-of-a-kind picture
of that creature (about 3 cents). Rarity, variant (Holo, Gold, Prism) and condition grade are
rolled by plain Python before any model call, best card last, with a pity timer that
guarantees a Legendary or better at least once every 10 packs.
"""
from __future__ import annotations

import json
import random
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from google.genai import types
from pydantic import BaseModel, ConfigDict, Field

from ..cards import binder
from ..cards.art import ALT_STYLES, alt_art_prompt, base_art
from ..cards.bosses import BOSSES
from ..cards.fx import pack_gif
from ..cards.game import HOUSES, PITY_PACKS, RARITIES, roll_pack
from ..cards.sets import SET_SIZE
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_output
from ..schemas.contracts import CreationResult, CreativeBrief, LlmOutput
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "card_pack"
SLOTS = 5


class PackForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    collector: str = Field(default="", max_length=30)  # your collector name (saved)
    description: str = Field(default="", max_length=500)  # adk web free text: ignored


class PackHype(LlmOutput):
    headline: str = Field(max_length=90)
    lines: list[str] = Field(min_length=1, max_length=SLOTS)


def _mime(data: bytes) -> str:
    return "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, PackForm)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        if form.collector.strip():
            binder.set_collector(form.collector)
        try:
            data = binder.spend_ticket()
        except binder.GameError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        rnd = random.Random(f"pack/{ctx.session.id}")
        slots = roll_pack(rnd, data["packs_since_hit"], list(BOSSES))
        for s in slots:
            if s["variant"] == "alt_art":
                s["alt_style"] = rnd.choice(ALT_STYLES)
        binder.note_pack(slots)
        pity = data["packs_since_hit"] + 1 >= PITY_PACKS
        alts = sum(s["variant"] == "alt_art" for s in slots)
        cost = (f" An Alt Art pull! Painting {alts} one-of-a-kind picture{'s' * (alts > 1)} "
                f"(about {3 * alts} cents)." if alts else " No images to paint: this pack is free.")
        yield Event(message=(f"Tearing open a Creatures of the North Pole pack for {binder.collector()} "
                             f"({data['tickets']} ticket{'s' * (data['tickets'] != 1)} left)."
                             + (" The pity timer kicked in: the last card is Legendary or better." if pity else "")
                             + cost),
                    state={"pack_slots": slots, "pack_pity": pity})
        yield Event(output=json.dumps({"slots": [{k: s[k] for k in ("rarity", "legend_id", "variant", "grade")}
                                                 for s in slots]}), route="ok")

    def make_printer(i: int):
        @node(name=f"{p}_printer_{i + 1}")
        async def printer(ctx: Context, node_input: Any) -> dict:
            """Only an Alt Art pull paints anything; every other card uses the set's base art."""
            slot = ctx.state["pack_slots"][i]
            if slot["variant"] != "alt_art":
                return {"slot": i, "painted": None, "note": "base art (free)"}
            card = binder.mint_legend(slot["legend_id"], variant="normal")
            ref_art = base_art(card.art)
            brief = CreativeBrief(
                title=card.name, description=card.species,
                image_prompt=alt_art_prompt(card.name, card.species, card.house, slot["alt_style"]),
                color_palette=["festive"], visual_style=slot["alt_style"][:120], aspect_ratio="4:5",
            )
            try:
                ref = await generate_artwork(
                    ctx, brief, slot=f"alt-art-{i + 1}", challenge_id=CHALLENGE,
                    references=[types.Part.from_bytes(data=ref_art, mime_type=_mime(ref_art))],
                    reference_labels=[f"Image 1: {card.name} the {card.species}, the creature to keep"],
                )
                return {"slot": i, "painted": ref.model_dump(), "note": "alt art painted"}
            except FriendlyStop as e:  # the card is still a Prism pull, never a lost card
                return {"slot": i, "painted": None, "note": f"alt art unavailable: {str(e)[:160]}"}
        return printer

    printers = [make_printer(i) for i in range(SLOTS)]
    join = JoinNode(name=f"{p}_join")

    @node(name=f"{p}_assemble")
    async def assemble(ctx: Context, node_input: dict[str, Any]):
        slots = ctx.state["pack_slots"]
        before = {c.legend_id for c in binder.all_cards()}
        made, faces, refs, pulls = [], [], [], []
        for i, slot in enumerate(slots):
            got = node_input[f"{p}_printer_{i + 1}"]
            variant, art = slot["variant"], None
            if variant == "alt_art":
                if got.get("painted"):
                    a = await ctx.load_artifact(got["painted"]["filename"], version=got["painted"]["version"])
                    art = a.inline_data.data if a and a.inline_data else None
                if art is None:
                    variant = "prism"
            card = binder.mint_legend(slot["legend_id"], variant=variant, grade=slot["grade"])
            card = binder.add_card(card, source="pack", art=art)
            png = binder.card_file(card.card_id).read_bytes()
            refs.append(await save_output(ctx, CHALLENGE, f"card-{i + 1}.png", png, "image/png"))
            faces.append((png, card.rarity, card.variant))
            new = card.legend_id not in before
            before.add(card.legend_id)
            made.append(card)
            pulls.append({"card_id": card.card_id, "name": card.name, "species": card.species,
                          "rarity": card.rarity, "variant": card.variant, "grade": card.grade,
                          "house": card.house, "rating": card.rating, "number": card.number_label(),
                          "new": new})
        gif = await save_output(ctx, CHALLENGE, "pack.gif", pack_gif(faces), "image/gif")
        yield Event(state={"pack_cards": [c.card_id for c in made], "pack_gif": gif.model_dump(),
                           "pack_refs": [r.model_dump() for r in refs], "pack_pulls": pulls})
        # Compact on purpose: the cards page reads the ids from this step to start the reveal.
        yield Event(output={"card_ids": [c.card_id for c in made], "new": [c["new"] for c in pulls]})

    announcer = make_agent(
        f"{p}_announcer", role="copywriter", model_for=model_for, output_schema=PackHype,
        instruction=(
            "You are Frost, the over-excited announcer at a trading card pack opening at the North "
            "Pole. The user message lists the five cards pulled, in reveal order (best last), with "
            "rarity, variant (Holo, Gold Foil, Prism and Alt Art are shiny special prints), "
            "condition grade 1-10 and whether it's NEW to the collection. Write a punchy headline "
            "(max 12 words) about the best pull, then one short line per card (max 14 words), "
            "hyping rare and shiny cards, being gently funny about Commons and battered grades. "
            "Festive puns welcome. Office-safe and kind."
        ),
    )

    @node(name=f"{p}_finish")
    async def finish(ctx: Context, node_input: Any):
        pulls = ctx.state["pack_pulls"]
        try:
            hype = as_model(node_input, PackHype)
        except ValueError:
            hype = None
        best = max(pulls, key=lambda c: (RARITIES.index(c["rarity"]), c["variant"] != "normal"))
        shiny = {"holo": "Holo ", "gold": "Gold Foil ", "prism": "Prism ", "alt_art": "Alt Art "}
        lines = "\n".join(
            f"- {c['number']} {shiny.get(c['variant'], '')}{c['rarity']} {c['name']} the {c['species']} "
            f"({HOUSES[c['house']]['glyph']} {c['house']}, Rating {c['rating']}, grade {c['grade']})"
            + (" NEW!" if c["new"] else " duplicate")
            for c in pulls)
        head = hype.headline if hype else f"Pull of the pack: {best['rarity']} {best['name']}!"
        gif = ctx.state["pack_gif"]
        owned = len({c.legend_id for c in binder.all_cards() if c.is_set_card})
        yield Event(message=(f"{head}\n{lines}\nYour set: {owned}/{SET_SIZE}. Saved to "
                             f"{describe_saved(CHALLENGE, ctx.session.id, as_ref(gif))}"))
        yield Event(output=CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE,
            title=f"{best['rarity']} pull: {best['name']}"[:80],
            description=(" ".join(hype.lines) if hype else lines)[:500],
            artwork=as_ref(gif), extra_artifacts=[as_ref(r) for r in ctx.state["pack_refs"]],
            image_operations_used=sum(1 for c in pulls if c["variant"] == "alt_art"),
        ).model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": tuple(printers)}),  # "invalid" ends the run: nothing spent
            (tuple(printers), join, assemble, announcer, finish),
        ],
    )


def as_ref(d: dict):
    from ..schemas.contracts import ArtifactReference

    return ArtifactReference.model_validate(d)
