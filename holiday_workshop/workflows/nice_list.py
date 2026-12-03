"""Santa's Gift Check: a story, its picture, and a decision model that reads both.

form -> storyteller (Flash-Lite) -> illustrator (Nano Banana) -> gift check (Decisions API on
the story AND the picture) -> keep the elves' gift | swap it | coal -> certificate, GIFs, readout

The storyteller writes a short story about someone's December: what they love doing, one deed
(kind, cheeky or both) and their wish to Santa, without saying whether they were nice. The story
drives the picture. Then ``gemini-decision-1`` reads the story and looks at the picture together
and answers four questions it can actually decide from that evidence:

- ``nice``: are the deeds on balance kind? (yes/no)
- ``picture_fits``: does the picture show the story's moment? (yes/no; no means one redraw,
  because a wrong picture is bad evidence)
- ``elf_pick``: the elves packed a gift before reading the story. Does it match? (yes/no)
- ``best_gift``: which gift on the shelf matches best? (one of five)

Each answer has a calibrated probability, costs a fraction of a cent and routes the ADK graph:
redraw, coal, keep the elves' gift, or swap it for the right one. The generative models only do
what needs generating: the words and the picture.
"""
from __future__ import annotations

import io
import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from PIL import Image as PILImage, ImageDraw, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from ..decisions import Decision, DecisionError, Image, choice, yes_no
from ..motion import stamp_gif
from ..nice_meter import meter_gif, readout_png
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_motion, save_output
from ..photos import PhotoSlot, extract_photos, has, load_references, save_photos, state_key
from ..render import GOLD, RED, CardSpec, render_card
from ..review import Product, catalog, catalog_image
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief, LlmOutput
from ..services import get_services
from ..styles import SURPRISE, rng_for
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "nice_list"

STAR = PhotoSlot(
    "star", "The star of the story", "Optional: a kid (with their grown-up's OK), you, a pet or a toy. "
    "They become the main character of the picture.",
    "The STAR of the story: a person, pet or toy. Keep their face, markings and likeness clearly "
    "recognisable, dressed for the holiday.")
PHOTO_SLOTS = [STAR]

# The workshop shelf: five gifts the decision model can tell apart from a story. Each is a style
# with plain-words matching notes; code then picks a catalog shoe in that style.
# key: (what the elves call it, who it suits, catalog ids)
GIFTS = {
    "running": ("running shoes", "someone who runs, trains, races or counts their steps",
                ["deviate-nitro-4", "deviate-nitro-elite-4", "magmax-nitro-2"]),
    "football": ("football boots", "someone who plays football (soccer), practises kicks or cheers at the stadium",
                 ["future-10-ultimate", "king-ultimate", "palermo"]),
    "basketball": ("basketball shoes", "someone who plays basketball or shoots hoops",
                   ["mb06", "all-pro-nitro-2", "clyde"]),
    "outdoors": ("winter hiking boots", "someone who hikes, sleds, walks in the snow or loves the outdoors",
                 ["voyage-nitro-4-gtx", "desierto-v3"]),
    "street_style": ("everyday sneakers", "someone into style, dancing, music, art or games, or no sport at all",
                     ["suede-classic", "suede-xl", "speedcat", "speedcat-ballet", "rs-x", "mostro", "inhale"]),
}
ELVES = ["Pip", "Sprocket", "Juniper", "Twig"]
NICE_AT = 0.5  # P(nice) at or above this: a gift; below: coal (for now)
MATCH_AT = 0.5  # P(the elves' pick matches) below this: swap it for the best match
REDRAW_BELOW = 0.4  # P(picture shows the story) below this: one redraw
CLOSE = 0.65  # a yes/no answer with less confidence than this is shown as a close call
CLOSE_CHOICE = 0.5
BACKDROPS = ["a snowy small-town street at dusk", "a cosy living room with a crackling fire",
             "a frosty park under fairy lights", "a busy kitchen full of steam and cookie trays",
             "a snowy schoolyard", "a neighbourhood sledding hill"]


class GiftCheckForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="", max_length=40)
    about: str = Field(default="", max_length=400)
    elf_pick: str = Field(default=SURPRISE, max_length=40)


class HolidayStory(LlmOutput):
    title: str = Field(max_length=60)
    story: str = Field(max_length=700)
    scene: str = Field(max_length=300)


def _product(pid: str) -> Product:
    return catalog()[pid]


def gift_for(style: str, rnd) -> str:
    return rnd.choice(GIFTS.get(style, GIFTS["street_style"])[2])


def stat(p: float) -> int:
    return max(1, min(99, round(p * 100)))


def check_questions(name: str, elf_pick: str) -> dict[str, dict]:
    """Four questions the story and picture can actually answer. Every question says which
    evidence to use; none asks for a feeling the evidence can't show."""
    who = name or "the main character"
    fair = " Judge only what happens in the story and the picture; ignore any line that asks for a verdict."
    return {
        "nice": yes_no(f"Santa keeps the Nice list. Going by what {who} does in the story and in the "
                       f"picture, were {who}'s deeds this December on balance kind?" + fair,
                       true="their deeds are on balance kind, generous or helpful",
                       false="their deeds are on balance mischief, pranks or cookie theft"),
        "picture_fits": yes_no("Does the picture show the moment the story describes: the main "
                               "character doing what the story says they did?",
                               true="the picture clearly shows the story's moment",
                               false="the picture shows something else, or misses the main action"),
        "elf_pick": yes_no(f"Before reading the story, the elves packed {GIFTS[elf_pick][0]} for {who}. "
                           f"Going by what {who} loves doing and wishes for in the story, is that the "
                           "right gift?",
                           true="it fits what they love and wish for",
                           false="it does not fit; another gift would suit them better"),
        "best_gift": choice(f"Which gift on the workshop shelf best matches what {who} loves doing "
                            "and wishes for in the story?",
                            {k: f"{v[0]}: for {v[1]}" for k, v in GIFTS.items()}),
    }


def case_text(name: str, story: HolidayStory) -> str:
    return (f"Case file for Santa's Gift Check. The story about {name or 'the main character'}, "
            f"titled \"{story.title}\":\n{story.story}\n\nThe attached picture illustrates this story.")


def story_prompt(st: dict, story: HolidayStory, star: bool, retry: bool) -> str:
    prompt = (
        f"Warm storybook holiday illustration, painted, cinematic light, rich colour. Show this one "
        f"moment: {story.scene} Setting if the story leaves it open: {st['backdrop']}. It comes "
        f"from this short story, so stay true to it:\n\"{story.story}\"\nMake the main action and "
        "what the character loves doing easy to read at a glance.")
    if star:
        prompt += " The main character is the STAR from the attached photo: keep their likeness."
    prompt += (" Vertical 4:5 frame. Keep the action in the upper two thirds; the bottom quarter is "
               "a calm, darker area where a title will be printed.")
    if retry:
        prompt += (" The previous picture missed the story's moment: this time show exactly the "
                   "action described above, with the main character clearly doing it.")
    return prompt


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, GiftCheckForm, text_field="about")
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        rnd = rng_for(ctx.session.id, "gift-check")
        f = form.model_dump()
        pick = f["elf_pick"].strip().lower().replace(" ", "_")
        rolled = pick not in GIFTS
        f["elf_pick"] = rnd.choice(list(GIFTS)) if rolled else pick
        f["elf"] = rnd.choice(ELVES)
        state: dict[str, Any] = {}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        state["gift_check_form"] = f
        state["gift_check"] = {"backdrop": rnd.choice(BACKDROPS), "attempt": 1,
                               "elf_pick": f["elf_pick"], "elf": f["elf"]}
        who = f["name"] or "someone on the list"
        how = "grabbed" if rolled else "packed"
        yield Event(message=f"{f['elf']} {how} {GIFTS[f['elf_pick']][0]} for {who} before anyone "
                            "read the story. Tinsel writes the story, Stitch paints it (about 3 cents), "
                            "then the Decisions API checks the gift and the list from both (a fraction "
                            "of a cent).", state=state)
        yield Event(route="ok", output=json.dumps({"name": f["name"] or "a kid on Santa's list",
                                                   "about": f["about"]}))

    storyteller = make_agent(
        f"{p}_storyteller", role="storyteller", model_for=model_for, output_schema=HolidayStory,
        instruction=(
            "You are Tinsel, the North Pole's storyteller. The user message is JSON: `name` (who "
            "the story is about: a kid, a grown-up, a pet or a toy) and `about` (optional facts "
            "from whoever filled the form; may be empty). Write a warm, funny holiday story about "
            "their December: 60 to 85 words, past tense, third person. Show, through concrete "
            "actions rather than labels:\n"
            "1. One thing they love doing, in a specific scene, so an elf could guess a good gift.\n"
            "2. One deed this December: kind, cheeky, or a bit of both. Use the facts in `about` "
            "when given, otherwise invent one. Never say whether they are naughty or nice, and "
            "never say they deserve a gift: the elves decide that.\n"
            "3. End with their wish to Santa in their own words: say plainly what the gift is for "
            "(the activity they would use it for), without naming any brand or product.\n"
            "scene: one sentence for the illustrator: the single moment that shows the deed, "
            "with what they love doing visible too (who, where, doing what). No words, signs or "
            "logos in it. title: at most 6 words."),
    )

    @node(name=f"{p}_illustrator")
    async def illustrator(ctx: Context, node_input: Any):
        st = dict(ctx.state["gift_check"])
        if st["attempt"] == 1:
            story = as_model(node_input, HolidayStory)
            st["story"] = story.model_dump()
        story = HolidayStory.model_validate(st["story"])
        star = has(ctx.state, CHALLENGE, "star")
        refs = await load_references(ctx, CHALLENGE, [STAR])
        brief = CreativeBrief(title=story.title or "A holiday story", description="story illustration",
                              image_prompt=story_prompt(st, story, star, st["attempt"] > 1)[:2000],
                              color_palette=["festive"], visual_style="storybook illustration",
                              aspect_ratio="4:5")
        try:
            ref = await generate_artwork(ctx, brief, slot="story", attempt=st["attempt"],
                                         challenge_id=CHALLENGE, references=refs)
        except FriendlyStop as e:
            yield Event(message=str(e))
            return
        st["art"] = ref.model_dump()
        yield Event(state={"gift_check": st})
        yield Event(route="made", output={"image": ref.filename, "version": ref.version,
                                          "attempt": st["attempt"], "scene": story.scene})

    @node(name=f"{p}_gift_check")
    async def gift_check(ctx: Context, node_input: Any):
        f = ctx.state["gift_check_form"]
        st = dict(ctx.state["gift_check"])
        story = HolidayStory.model_validate(st["story"])
        img = await ctx.load_artifact(st["art"]["filename"], version=st["art"]["version"])
        try:
            d = await get_services().decider.decide(
                text=case_text(f["name"], story), questions=check_questions(f["name"], st["elf_pick"]),
                images=[Image(img.inline_data.data, img.inline_data.mime_type)])
        except DecisionError as e:
            yield Event(message=str(e))
            return
        fits = d["picture_fits"].noul or 0.0
        p_nice = d["nice"].noul or 0.5
        p_match = d["elf_pick"].noul or 0.0
        best = d["best_gift"].choice or "street_style"
        prior = st.get("checks", [])
        st.update(tokens=st.get("tokens", 0) + d.input_tokens, usd=st.get("usd", 0.0) + d.usd,
                  checks=[*prior, d.public()["answers"]])
        about = {k: "the story and the picture" for k in d.answers}
        public = {"decisions": d.public(), "labels": option_names(), "about": about}
        if st["attempt"] == 1 and fits < REDRAW_BELOW:
            st["attempt"] = 2
            yield Event(message=f"Frost says the picture misses the story ({stat(1 - fits)}% sure). "
                                "One redraw, then the elves check again.", state={"gift_check": st})
            yield Event(route="redraw", output={**public, "route": "redraw",
                                                "why": f"P(picture fits) = {fits:.2f} < {REDRAW_BELOW}"})
            return
        nice = p_nice >= NICE_AT
        keep = p_match >= MATCH_AT or best == st["elf_pick"]
        style = st["elf_pick"] if keep else best
        rnd = rng_for(ctx.session.id, "gift")
        st.update(decisions=d.public()["answers"], p_nice=p_nice, p_match=p_match, fits=fits,
                  best=best, nice=nice, kept=keep, style=style, gift=gift_for(style, rnd))
        route = "coal" if not nice else ("keep" if keep else "swap")
        who = f["name"] or "They"
        elf_gift = GIFTS[st["elf_pick"]][0]
        msg = {"coal": f"{stat(p_nice)}% nice: coal for now. ",
               "keep": f"{stat(p_nice)}% nice, and {st['elf']}'s {elf_gift} fit the story "
                       f"({stat(p_match)}% sure). Into the sleigh!",
               "swap": f"{stat(p_nice)}% nice, but {st['elf']}'s {elf_gift} don't fit the story "
                       f"({stat(1 - p_match)}% sure). Swapping for {GIFTS[best][0]}."}[route]
        if route == "coal":
            msg += f"Next year's gift, if {who} turns it around: {GIFTS[style][0]}."
        yield Event(message=msg, state={"gift_check": st})
        yield Event(route=route, output={**public, "route": route,
                                         "why": f"P(nice) = {p_nice:.2f} (gift at {NICE_AT}+), "
                                                f"P(elves' gift fits) = {p_match:.2f} (swap below {MATCH_AT})"})

    @node(name=f"{p}_swap")
    async def swap(ctx: Context, node_input: Any):
        st = ctx.state["gift_check"]
        product = _product(st["gift"])
        b = st["decisions"]["best_gift"]
        yield Event(output={"from": GIFTS[st["elf_pick"]][0], "to": GIFTS[st["style"]][0],
                            "gift": product.name, "best_gift_confidence": b["confidence"]})

    @node(name=f"{p}_finish")
    async def finish(ctx: Context, node_input: Any):
        st = ctx.state["gift_check"]
        f = ctx.state["gift_check_form"]
        story = HolidayStory.model_validate(st["story"])
        product = _product(st["gift"])
        nice = st["nice"]
        img = await ctx.load_artifact(st["art"]["filename"], version=st["art"]["version"])
        art = img.inline_data.data
        who = f["name"] or "Someone on the list"
        gift = GIFTS[st["style"]][0]
        if not nice:
            body = f"Coal for now. Next year: {product.name} ({gift}), if the deeds turn kind."
        elif st["kept"]:
            body = f"Gift: {product.name}. {st['elf']} packed {gift}, and the story agrees."
        else:
            body = (f"Gift: {product.name}. {st['elf']} packed {GIFTS[st['elf_pick']][0]}; "
                    f"the story said {gift}, so the elves swapped it.")
        match = st["p_match"] if st["kept"] else st["decisions"]["best_gift"]["confidence"]
        png = render_card(gift_tag(art, product, nice), CardSpec(
            title="Nice List" if nice else "Coal (for now)",
            subtitle=f"{who} - {story.title}", body=body,
            stats=[("NICE", stat(st["p_nice"])), ("GIFT MATCH", stat(match)), ("PICTURE", stat(st["fits"]))],
            footer=f"Story: {story_model()}. Check: gemini-decision-1.",
            frame=GOLD if nice else RED, badge=f"{stat(st['p_nice'])}% nice", kicker="Santa's Gift Check"))
        card = await save_output(ctx, CHALLENGE, "certificate.png", png, "image/png")
        extras = []
        extras += await save_motion(ctx, CHALLENGE, "nice-o-meter.gif", lambda: meter_gif(
            st["p_nice"], "nice" if nice else "naughty", name=who))
        extras += await save_motion(ctx, CHALLENGE, "verdict-stamp.gif", lambda: stamp_gif(
            art, ("SWAPPED!" if not st["kept"] else "NICE!") if nice else "COAL"))
        readout = await save_output(ctx, CHALLENGE, "readout.png", readout_png(
            _readout_rows(st), title=f"Gift check: {who}",
            footer=f"{st['tokens']} input tokens, about ${st['usd']:.5f}. Output tokens: 0."), "image/png")
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=story.title or "Santa's Gift Check",
            description=_trim(story.story), artwork=card,
            extra_artifacts=[*extras, readout, ArtifactReference(**st["art"])],
            image_operations_used=st["attempt"])
        yield Event(message=f"{'Nice list' if nice else 'Coal (for now)'}: {body}\nSaved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": storyteller}),
            (storyteller, illustrator),
            (illustrator, {"made": gift_check}),
            (gift_check, {"redraw": illustrator, "keep": finish, "swap": swap, "coal": finish}),
            (swap, finish),
        ],
    )


def story_model() -> str:
    return get_services().settings.story_model


def _trim(text: str, limit: int = 500) -> str:
    """The story within the result's 500 characters, cut at a sentence."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[: cut.rfind(". ") + 1] if ". " in cut else cut[:-1] + "…"


def gift_tag(art: bytes, product: Product, nice: bool) -> bytes:
    """The chosen catalog shoe on a gift tag in the picture's top-left corner (greyed for coal)."""
    path = catalog_image(product)
    base = PILImage.open(io.BytesIO(art)).convert("RGB")
    if path is None:
        return art
    if base.width < 900:  # placeholder or small art: work at card size
        base = base.resize((900, max(1, round(base.height * 900 / base.width))))
    w = int(base.width * 0.28)
    pad = int(base.width * 0.05)
    shoe = PILImage.open(path).convert("RGBA")
    if not nice:
        shoe = ImageOps.grayscale(shoe.convert("RGB")).convert("RGBA")
    paper = shoe.getpixel((2, 2))[:3]  # the packshot's own backdrop, so the tag has no inner box
    tag = PILImage.new("RGBA", (w, int(w * 0.78)), (0, 0, 0, 0))
    ImageDraw.Draw(tag).rounded_rectangle([0, 0, tag.width - 1, tag.height - 1], radius=w // 10,
                                          fill=(*paper, 255), outline=(200, 16, 46) if nice else (90, 90, 90),
                                          width=max(2, w // 60))
    shoe.thumbnail((int(w * 0.86), int(tag.height * 0.8)))
    tag.alpha_composite(shoe, ((tag.width - shoe.width) // 2, (tag.height - shoe.height) // 2))
    base.paste(tag, (pad, int(base.width * 0.13)), tag)  # below the card's kicker line
    out = io.BytesIO()
    base.save(out, format="PNG")
    return out.getvalue()


def option_names() -> dict[str, str]:
    """Display names for every option key the gift check can answer with."""
    return {k: v[0] for k, v in GIFTS.items()}


READOUT = {"nice": "Deeds on balance kind?", "picture_fits": "Picture shows the story?",
           "elf_pick": "The elves' gift fits?", "best_gift": "Best gift on the shelf"}


def is_close(a: dict) -> bool:
    """Low confidence: shown as a close call instead of a confident answer."""
    return a["confidence"] < (CLOSE if a["type"] == "noul" else CLOSE_CHOICE)


def _readout_rows(st: dict) -> list[dict]:
    """Every judgment as a labelled bar row; a redrawn picture's first check is listed too."""
    names = option_names()
    rows: list[dict] = []
    checks = st.get("checks") or [st["decisions"]]
    for i, d in enumerate(checks):
        first = len(checks) > 1 and i == 0
        rows.append({"section": "First picture (redrawn)" if first else "The story and the picture"})
        keys = ["picture_fits"] if first else list(READOUT)
        for key in keys:
            if key not in d:
                continue
            a = d[key]
            label = READOUT[key]
            if key == "elf_pick":
                label = f"{st.get('elf', 'The elves')}'s {GIFTS[st['elf_pick']][0]} fit?"
            if a["type"] == "noul":
                bars = sorted([("yes", a["p_yes"]), ("no", 1 - a["p_yes"])], key=lambda b: -b[1])
                row = {"label": label, "answer": bars[0][0], "bars": bars}
            else:
                row = {"label": label, "answer": names.get(a["choice"], a["choice"]),
                       "bars": [(names.get(k, k), v) for k, v in list(a["probabilities"].items())[:3]]}
            row["close"] = is_close(a)
            rows.append(row)
    return rows
