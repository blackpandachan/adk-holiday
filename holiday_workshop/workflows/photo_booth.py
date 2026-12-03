"""Elf Photo Booth: edit your own photo with Nano Banana, or blend more photos into it.

form + photos -> Jingle plans the edit -> one image edit (keeps the photo's shape) -> before/after

One image. This is Nano Banana's headline trick: conversational image editing. Attach any photo
(your dog, your desk, a team picture, or a result from another workflow) and pick a festive
edit, or write your own. Attach up to two more photos to blend them in: "put my dog in this
office photo". In adk web, send another message in the same session ("now make it snow") to
edit the last result again, as Google's multi-turn editing notebook does with a chat.
"""
from __future__ import annotations

import io
import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from ..motion import wipe_gif
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_motion, save_output
from ..photos import ADD, SOURCE, References, extract_photos, load_references, save_photos, state_key
from ..render import MINT, render_page
from ..schemas.contracts import CreationResult, CreativeBrief, LlmOutput
from ..styles import SURPRISE, rng_for
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "photo_booth"
PHOTO_SLOTS = [SOURCE, *ADD]

# Festive edits, phrased the way Google's editing guides suggest: say exactly what changes and
# what stays. Jingle adapts the chosen one to the actual photo.
EDITS = {
    "santa hat": "Add a red velvet Santa hat with a fluffy white trim to every person and pet, "
                 "sitting naturally on their heads with correct shadows.",
    "let it snow": "Turn the scene into a snowy winter day: fresh snow on every surface, flakes "
                   "falling, breath visible in the cold, a cool blue daylight.",
    "gingerbread world": "Rebuild everything except the people and pets out of gingerbread, "
                         "icing and candy, keeping every object's shape and position.",
    "ugly sweater": "Dress the main subject in a loud knitted ugly holiday sweater with "
                    "reindeer, snowflakes and pom-poms, fitted naturally to their pose.",
    "north pole": "Replace the background with Santa's North Pole workshop village at blue "
                  "hour: snowy rooftops, glowing windows, a candy-striped pole.",
    "toy version": "Turn the main subject into a glossy collectible vinyl toy standing on a "
                   "small round display base, same pose and colours.",
    "winter games podium": "Put the main subject on top of a snowy winter games podium with a "
                           "gold medal around their neck and red and white confetti falling.",
    "string lights": "Relight the scene for a holiday night: warm string lights draped across "
                     "it, a soft glow on faces, a red rim light, the rest in deep blue shadow.",
    "elf makeover": "Give every person and pet pointy elf ears, a green and red elf hat and a "
                    "tiny jingle bell, nothing else changed.",
    "holiday card": "Make it a holiday greeting-card photo: add tasteful garlands and fairy "
                    "lights around the edges and leave clean empty space at the top for a greeting.",
}


class BoothForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edit: str = Field(default=SURPRISE, max_length=80)  # an EDITS key, or empty with an instruction
    instruction: str = Field(default="", max_length=500)  # your own edit, in plain words


class EditPlan(LlmOutput):
    title: str = Field(max_length=40)  # two to four words for the page
    edit_prompt: str = Field(max_length=1500)  # the precise instruction for the image model
    caption: str = Field(max_length=140)  # one playful line for the page


def side_by_side(before: bytes, after: bytes, gap: int = 24) -> bytes:
    """Before and after, same height, on black. Drawn locally (free)."""
    a = Image.open(io.BytesIO(before)).convert("RGB")
    b = Image.open(io.BytesIO(after)).convert("RGB")
    h = min(a.height, b.height, 900)
    a = a.resize((int(a.width * h / a.height), h), Image.LANCZOS)
    b = b.resize((int(b.width * h / b.height), h), Image.LANCZOS)
    out = Image.new("RGB", (a.width + b.width + gap, h), (12, 12, 14))
    out.paste(a, (0, 0))
    out.paste(b, (a.width + gap, 0))
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, BoothForm, text_field="instruction")
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        turn = int(ctx.state.get("booth_turn", 0)) + 1
        state: dict[str, Any] = {"booth_turn": turn}
        if photos and "source" not in photos:
            yield Event(message="Attach the photo to edit first, then the photos to blend in. "
                                "Nothing was spent.", route="invalid")
            return
        if photos:
            saved = await save_photos(ctx, CHALLENGE, photos)
            state[state_key(CHALLENGE)] = saved
            source = saved["source"]
        elif ctx.state.get("booth_last"):  # multi-turn: edit the previous result again
            source = ctx.state["booth_last"]
            state[state_key(CHALLENGE)] = {}
        else:
            yield Event(message="Attach a photo to edit (a pet, your desk, a team picture or any "
                                "result you made here). Nothing was spent.", route="invalid")
            return
        if form.edit == SURPRISE and not form.instruction.strip():
            form = form.model_copy(update={"edit": rng_for(ctx.session.id, f"booth{turn}").choice(sorted(EDITS))})
        elif form.edit == SURPRISE:
            form = form.model_copy(update={"edit": ""})
        state.update({"booth_form": form.model_dump(), "booth_source": source})
        n_add = len([r for r in photos if r.startswith("add_")])
        what = form.instruction.strip() or form.edit
        yield Event(message=(("Editing your last result again" if not photos else "Editing your photo")
                             + f": {what}" + (f", blending in {n_add} more photo(s)" if n_add else "")
                             + ". Making 1 image (about 3 cents)."), state=state)
        yield Event(route="ok", output=json.dumps({
            "preset_edit": EDITS.get(form.edit, ""), "your_instruction": form.instruction,
            "add_ins": n_add, "edit_round": turn}))

    stylist = make_agent(
        f"{p}_stylist", role="art_director", model_for=model_for, output_schema=EditPlan,
        instruction=(
            "You are Jingle, the elf running the North Pole photo booth. The user message holds an "
            "edit request for a photo the image model will see as Image 1 (you can't see it). "
            "Write 'edit_prompt': one precise editing instruction in plain sentences. Start with "
            "'Using Image 1,' then say exactly what to change, using your_instruction if given, "
            "otherwise preset_edit. If add_ins is 1 or 2, Images 2 and 3 are things to blend in: "
            "say where each goes and that it must match Image 1's light, perspective and grain. "
            "End by listing what must stay exactly the same: faces and likeness of every person "
            "and pet, the framing, the composition and everything not mentioned. Keep it festive, "
            "kind and safe for work; never change anyone's body, age, skin or identity. 'title': "
            "two to four punchy words. 'caption': one playful line about the edit."
        ),
    )

    @node(name=f"{p}_edit")
    async def edit(ctx: Context, node_input: Any):
        plan = as_model(node_input, EditPlan)
        src = ctx.state["booth_source"]
        source = await ctx.load_artifact(src["filename"], version=src["version"])
        if source is None:
            yield Event(message="The photo to edit could not be loaded. Nothing was spent.")
            return
        refs = References([source], [SOURCE.prompt_label])
        adds = await load_references(ctx, CHALLENGE, ADD)
        refs.parts += adds.parts
        refs.labels += adds.labels
        turn = int(ctx.state.get("booth_turn", 1))
        brief = CreativeBrief(title=plan.title, description=plan.caption,
                              image_prompt=plan.edit_prompt, color_palette=["as in the photo"],
                              visual_style="photo edit", aspect_ratio="1:1")
        try:
            # keep_aspect: an edit keeps the input photo's shape (no aspect ratio is sent).
            art = await generate_artwork(ctx, brief, slot=f"edit-{turn}", challenge_id=CHALLENGE,
                                         references=refs, keep_aspect=True)
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        after = await ctx.load_artifact(art.filename, version=art.version)
        before_b, after_b = source.inline_data.data, after.inline_data.data
        try:
            pair = side_by_side(before_b, after_b)
        except Exception:  # noqa: BLE001 - an unreadable source still leaves the edit itself
            pair = after_b
        form = ctx.state["booth_form"]
        page = render_page(pair, title=plan.title, subtitle=plan.caption, kicker="Photo Booth",
                           footer=f"Edit {turn}: before / after", accent=MINT)
        card = await save_output(ctx, CHALLENGE, f"before-after-{turn}.png", page, "image/png")
        motion = await save_motion(ctx, CHALLENGE, f"wipe-{turn}.gif",
                                   lambda: wipe_gif(before_b, after_b))
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=plan.title,
            description=f"{plan.caption}\nEdit: {form.get('instruction') or form.get('edit')}",
            artwork=card, extra_artifacts=[*motion, art], image_operations_used=1)
        yield Event(state={"booth_last": art.model_dump()},
                    message=(f"'{plan.title}' is ready. Send another instruction to keep editing it."
                             f"\nSaved to {describe_saved(CHALLENGE, ctx.session.id, card)}"))
        yield Event(output=result.model_dump())

    return Workflow(name=name, edges=[
        ("START", intake),
        (intake, {"ok": stylist}),  # "invalid" has no edge: the run ends, nothing spent
        (stylist, edit),
    ])
