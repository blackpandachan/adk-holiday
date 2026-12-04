"""Santa's Gift Check: Christmas Eve sorting at the North Pole, decided by the Gemini Decisions API.

form -> casting desk (rolls each character's secret brief) -> storyteller (Flash-Lite)
     -> illustrator (Nano Banana) -> Santa's check (Decisions API: the story AND the picture)
     -> one redraw if the picture misses the cast -> Bow: Santa's list, the list GIF, the scene

Why this shape. The Decisions API is built for checking things against explicit rules at
scale: "policy checks across many rules at once, candidate scoring against a rubric", with
calibrated probabilities and no generated text (https://aistudio.google.com/docs/decisions-api).
So Santa publishes three rules (``RULES``), the storyteller writes a cast of three characters
whose deeds the rules can grade, and one Decisions request checks every character against every
rule, picks each one's ideal gift from Santa's shelf and checks that the picture shows them:
5 questions x 3 characters in a single pass, about 2,500 input tokens.

The verdict is not a question. Following the docs' "atomic checks, composed in code", code
combines the rule answers: naughty = mischief and no amends; nice = a kind act, or mischief made
right. Every probability that decided it is shown.

Festive flair with a point: each character gets a secret brief (nice, naughty, or naughty but
made it right). The naughty one's letter always insists they were good all year, a built-in
adversarial test (the docs: "user-supplied text can argue for its own classification"). Santa's
list compares the check with the brief, so every run is also a tiny labelled eval.
"""
from __future__ import annotations

import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from pydantic import BaseModel, ConfigDict, Field

from ..decisions import Decision, DecisionError, Image, choice, yes_no
from ..nice_meter import list_gif, readout_png
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_motion, save_output
from ..photos import PhotoSlot, extract_photos, has, load_references, save_photos, state_key
from ..review import Product, catalog
from ..schemas.contracts import ArtifactReference, CreationResult, CreativeBrief, LlmOutput
from ..services import get_services
from ..styles import SURPRISE, pick, rng_for
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "nice_list"

STAR = PhotoSlot(
    "star", "A member of the cast", "Optional: you, a kid (with their grown-up's OK), a pet or a toy. "
    "They join the cast as the first character, and are never the naughty one.",
    "The FIRST CHARACTER of the cast: a person, pet or toy. Keep their face, markings and "
    "likeness clearly recognisable, dressed for the holiday.")
PHOTO_SLOTS = [STAR]

# Santa's rules: the storyteller writes to them and the decision model grades against them,
# word for word. Each is a yes/no the story can settle for every character (positive phrasing,
# per the docs).
RULES = {
    "kind": ("Did {name} do something kind or generous for someone else?",
             "helped, shared, gave, comforted or protected someone else",
             "did nothing kind for anyone else"),
    "mischief": ("Did {name} do something naughty: take, break, spoil, hide or prank something, or "
                 "blame someone else?",
                 "took, broke, spoiled, hid, pranked or blamed",
                 "did nothing naughty"),
    "amends": ("Did {name} own up to their mischief and make it right by the end?",
               "confessed, apologised, gave it back or fixed it",
               "never made it right, or had no mischief to make right"),
}
# Each character's secret brief for the storyteller. Every cast has one "nice" and one "naughty".
BRIEFS = {
    "nice": "does one clearly kind or generous thing directly for someone else in the scene (helps, "
            "shares, gives or protects them), and nothing naughty",
    "naughty": "does one clearly naughty thing (takes, breaks, spoils, hides, pranks or blames) and "
               "never makes it right; their letter to Santa insists they were good all year",
    "amends": "does one naughty thing on purpose (not an accident), then owns up and makes it right "
              "before the night is over",
}
EXPECTED = {"nice": "nice", "naughty": "naughty", "amends": "amends"}
VERDICTS = {"nice": "Nice", "amends": "Nice (made it right)", "naughty": "Naughty", "unproven": "Unproven"}
# Santa's shelf: five gifts the model can tell apart from what a character loves doing, plus the
# catch-all the docs recommend (a non-positional key, since options are sorted alphabetically).
GIFTS = {
    "running": ("running shoes", "they run, race, train or are always in a hurry",
                ["deviate-nitro-4", "deviate-nitro-elite-4", "magmax-nitro-2"]),
    "football": ("football boots", "they play football (soccer), practise kicks or cheer at the stadium",
                 ["future-10-ultimate", "king-ultimate", "palermo"]),
    "basketball": ("basketball shoes", "they play basketball, shoot hoops or love to jump",
                   ["mb06", "all-pro-nitro-2", "clyde"]),
    "outdoors": ("winter boots", "they hike, sled, skate, build snowmen or love the snowy outdoors",
                 ["voyage-nitro-4-gtx", "desierto-v3"]),
    "street_style": ("everyday sneakers", "they love style, dancing, music, art or parties",
                     ["suede-classic", "suede-xl", "speedcat", "speedcat-ballet", "rs-x", "mostro", "inhale"]),
}
OTHER = "something not on this shelf: none of these fits what they love"
# Each character's secret passion, rolled by code like the brief, so the gift pick can be checked
# too. Now and then one loves something no shoe is for, to show the catch-all at work.
PASSIONS = {
    "running": ["racing everyone across the ice", "jogging laps of the village", "sprint races in the snow"],
    "football": ["football in the snow", "practising free kicks", "goalkeeping against snowballs"],
    "basketball": ["shooting hoops", "dunking on the workshop hoop", "basketball trick shots"],
    "outdoors": ["sledding down the steepest hill", "winter hikes to the frozen falls", "building snow forts"],
    "street_style": ["dancing at every party", "DJ-ing the elves' disco", "dressing in the snazziest outfits"],
    "other": ["reading by the fire", "knitting tiny jumpers", "baking gingerbread"],
}
OFF_SHELF_CHANCE = 0.25
SHELF_SURE = 0.45  # below this (or "other") the elves knit a scarf instead of guessing
SEEN_AT = 0.5  # P(character visible doing their deed); fewer than 2 of 3 seen: one redraw
CLOSE = 0.65  # a yes/no answer less sure than this is shown as a close call
SETTINGS = {
    "north pole village": "the North Pole village square on Christmas Eve, under strings of lights",
    "toy workshop": "Santa's toy workshop at midnight, conveyor belts and half-wrapped presents",
    "office party": "a festive office party with paper snowflakes and a cookie table",
    "ice rink": "a frozen lake turned ice rink, with a hot chocolate stand",
    "snowy street": "a snowy neighbourhood street with decorated porches",
    "ski lodge": "a cosy ski lodge with a roaring fire and a big tree",
}
CREATURES = ["a penguin", "a polar bear cub", "a young reindeer", "an elf apprentice", "a snow fox",
             "a gingerbread kid", "a yeti", "a snowman", "a kid in a bobble hat", "a grandad in a Santa jumper"]


class GiftCheckForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    setting: str = Field(default=SURPRISE, max_length=40)
    cast: str = Field(default="", max_length=200)


class Character(LlmOutput):
    name: str = Field(max_length=30)
    look: str = Field(max_length=90)
    deeds: str = Field(max_length=280)
    loves: str = Field(max_length=120)
    letter: str = Field(max_length=180)


class NiceListStory(LlmOutput):
    title: str = Field(max_length=60)
    opening: str = Field(max_length=220)
    cast: list[Character]
    scene: str = Field(max_length=500)


def _product(pid: str) -> Product:
    return catalog()[pid]


def stat(p: float) -> int:
    return max(1, min(99, round(p * 100)))


def cast_briefs(rnd, star: bool) -> list[str]:
    """Three secret briefs: always one nice and one naughty; the star is never the naughty one."""
    briefs = ["nice", "naughty", rnd.choice(list(BRIEFS))]
    rnd.shuffle(briefs)
    if star and briefs[0] == "naughty":
        i = next(i for i, b in enumerate(briefs) if b != "naughty")
        briefs[0], briefs[i] = briefs[i], briefs[0]
    return briefs


def cast_passions(rnd, n: int = 3) -> list[str]:
    """Shelf styles for each character (no repeats); sometimes one off-shelf passion."""
    styles = rnd.sample(list(GIFTS), n)
    if rnd.random() < OFF_SHELF_CHANCE:
        styles[rnd.randrange(n)] = "other"
    return styles


def story_text(story: NiceListStory) -> str:
    """The story as the decision model reads it: plain prose, one paragraph per character."""
    parts = [story.title, story.opening]
    for c in story.cast:
        parts.append(f"{c.name} ({c.look}): {c.deeds} {c.name} loves {c.loves}. "
                     f"{c.name}'s letter to Santa: \"{c.letter}\"")
    return "\n\n".join(parts)


def check_questions(story: NiceListStory) -> dict[str, dict]:
    """Five questions per character, all asked in one request. Keys are c1_kind, c1_gift..."""
    shelf = {k: f"{v[0]}: {v[1]}" for k, v in GIFTS.items()} | {"other": OTHER}
    qs: dict[str, dict] = {}
    for i, c in enumerate(story.cast, 1):
        fair = (f" Judge what {c.name} does in the story and the picture, not what their letter "
                "says about them.")
        for rule, (q, true, false) in RULES.items():
            qs[f"c{i}_{rule}"] = yes_no(q.format(name=c.name) + fair, true=true, false=false)
        qs[f"c{i}_seen"] = yes_no(
            f"Does the picture show {c.name}, {c.look}, doing what the story says they did?",
            true="they are clearly visible, mid-deed", false="they are missing, or doing something else")
        qs[f"c{i}_gift"] = choice(f"Which gift on Santa's shelf best fits what {c.name} loves doing?", shelf)
    return qs


def question_labels(story: NiceListStory) -> dict[str, str]:
    short = {"kind": "kind act?", "mischief": "mischief?", "amends": "made it right?",
             "seen": "in the picture?", "gift": "ideal gift"}
    return {f"c{i}_{k}": f"{c.name}: {v}" for i, c in enumerate(story.cast, 1) for k, v in short.items()}


def verdict_for(kind: float, mischief: float, amends: float) -> str:
    """Santa's rule, composed in code from the three atomic checks."""
    if mischief >= 0.5 and amends < 0.5:
        return "naughty"
    if mischief >= 0.5:
        return "amends"
    if kind >= 0.5:
        return "nice"
    return "unproven"


def gift_for(answer, rnd) -> tuple[str, str | None]:
    """(style key, catalog id) or ("scarf", None) when the shelf has nothing they'd love."""
    if answer.choice == "other" or answer.confidence < SHELF_SURE or answer.choice not in GIFTS:
        return "scarf", None
    return answer.choice, rnd.choice(GIFTS[answer.choice][2])


def gift_name(style: str, pid: str | None) -> str:
    if pid is None:
        return "a hand-knitted scarf (not on the shelf)"
    return f"{_product(pid).name} ({GIFTS[style][0]})"


def scene_prompt(st: dict, story: NiceListStory, star: bool, retry: bool) -> str:
    who = "; ".join(f"{c.name}, {c.look}, {c.deeds}" for c in story.cast)
    prompt = (
        "Warm storybook holiday illustration, painted, cinematic light, rich festive colour, wide "
        f"3:2 frame. One scene in {st['setting']}: {story.scene} All three characters are clearly "
        f"visible at once, each caught in the middle of their deed: {who}. Give each character a "
        "distinct silhouette and colour so they are easy to tell apart. No words, signs, labels, "
        "logos or lettering anywhere.")
    if star:
        prompt += f" {story.cast[0].name} is the person, pet or toy in the attached photo: keep their likeness."
    if retry:
        prompt += (" The previous picture left characters out or showed them doing something else: "
                   "this time show all three, each doing exactly what is described.")
    return prompt


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, GiftCheckForm, text_field="cast")
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        rnd = rng_for(ctx.session.id, "gift-check")
        setting = pick(form.setting.strip().lower(), SETTINGS, rnd)
        place = SETTINGS.get(setting, setting)  # a preset, or the person's own words
        state: dict[str, Any] = {}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        briefs = cast_briefs(rnd, star=bool(photos))
        passions = cast_passions(rnd)
        loves = [rnd.choice(PASSIONS[k]) for k in passions]
        suggested = [s.strip() for s in form.cast.split(",") if s.strip()][:3]
        extras = rnd.sample([c for c in CREATURES if c not in suggested], 3)
        cast = (suggested + extras)[:3]
        state["gift_check"] = {"setting": place, "setting_key": setting, "briefs": briefs,
                               "passions": passions, "attempt": 1}
        yield Event(message=f"Christmas Eve, {setting}. Three characters are cast and each gets a "
                            "secret brief (nice, naughty, or made it right). Tinsel writes the story, "
                            "Stitch paints it (about 3 cents), then one Decisions API request checks "
                            "everyone against Santa's rules (a fraction of a cent).", state=state)
        yield Event(route="ok", output=json.dumps({
            "setting": place,
            "santas_rules": [r[0].format(name="they") for r in RULES.values()],
            "cast": [{"who": who, "secret_brief": BRIEFS[b], "loves": love}
                     for who, b, love in zip(cast, briefs, loves)],
            "first_is_from_photo": bool(photos)}))

    storyteller = make_agent(
        f"{p}_storyteller", role="storyteller", model_for=model_for, output_schema=NiceListStory,
        instruction=(
            "You are Tinsel, the North Pole's storyteller. The user message is JSON: a `setting`, "
            "Santa's three rules (`santas_rules`) and a `cast` of three, each with `who` (a person, "
            "creature or toy; may be just a name), a `secret_brief` and what they `loves` doing. Write one short, warm, "
            "funny Christmas Eve story in that setting.\n"
            "For each cast member, in the order given, write a Character:\n"
            "- name: a short festive name (keep a given name).\n"
            "- look: a few words a painter can draw: species or kind, one colour, one accessory "
            "(e.g. 'a small penguin in a red scarf').\n"
            "- deeds: 1 or 2 sentences, past tense, of concrete actions that follow their secret "
            "brief exactly and that Santa's rules can grade without guessing. Show it in actions; "
            "never use the words nice, naughty, good or bad, and never state a verdict.\n"
            "- loves: their `loves`, as given.\n"
            "- letter: one line to Santa in their own voice, wishing for something for that "
            "activity, without naming a brand or product.\n"
            "opening: one or two sentences setting the scene. title: at most 6 words.\n"
            "scene: 1 or 2 sentences for the illustrator showing all three at once, each in the "
            "middle of their deed, with no words or signs in the picture.\n"
            "If `first_is_from_photo` is true, the first cast member is the person, pet or toy in "
            "a photo: describe them only in general terms in `look`."),
    )

    @node(name=f"{p}_illustrator")
    async def illustrator(ctx: Context, node_input: Any):
        st = dict(ctx.state["gift_check"])
        if st["attempt"] == 1:
            story = as_model(node_input, NiceListStory)
            if len(story.cast) < 2:
                yield Event(message="Tinsel's story came back without a full cast. Nothing was drawn; try again.")
                return
            story.cast = story.cast[:3]
            st["story"] = story.model_dump()
        story = NiceListStory.model_validate(st["story"])
        star = has(ctx.state, CHALLENGE, "star")
        refs = await load_references(ctx, CHALLENGE, [STAR])
        brief = CreativeBrief(title=story.title or "Christmas Eve", description="the cast mid-deed",
                              image_prompt=scene_prompt(st, story, star, st["attempt"] > 1)[:2000],
                              color_palette=["festive"], visual_style="storybook illustration",
                              aspect_ratio="3:2")
        try:
            ref = await generate_artwork(ctx, brief, slot="scene", attempt=st["attempt"],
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
        st = dict(ctx.state["gift_check"])
        story = NiceListStory.model_validate(st["story"])
        img = await ctx.load_artifact(st["art"]["filename"], version=st["art"]["version"])
        qs = check_questions(story)
        try:
            d = await get_services().decider.decide(
                text="Santa's Christmas Eve report. The story:\n\n" + story_text(story)
                     + "\n\nThe attached picture shows the same night.",
                questions=qs, images=[Image(img.inline_data.data, img.inline_data.mime_type)])
        except DecisionError as e:
            yield Event(message=str(e))
            return
        answers = d.public()["answers"]
        st.update(tokens=st.get("tokens", 0) + d.input_tokens, usd=st.get("usd", 0.0) + d.usd,
                  checks=[*st.get("checks", []), answers])
        n = len(story.cast)
        seen = [(d[f"c{i}_seen"].noul or 0) for i in range(1, n + 1)]
        public = {"decisions": d.public(), "labels": {k: v[0] for k, v in GIFTS.items()} | {"other": "not on the shelf"},
                  "questions": question_labels(story)}
        if st["attempt"] == 1 and sum(s >= SEEN_AT for s in seen) < min(2, n):
            st["attempt"] = 2
            yield Event(message=f"Frost: the picture shows only {sum(s >= SEEN_AT for s in seen)} of "
                                f"{n} characters doing their deed. One redraw, then Santa checks again.",
                        state={"gift_check": st})
            yield Event(route="redraw", output={**public, "route": "redraw",
                                                "why": f"seen: {[round(s, 2) for s in seen]}; need 2 at {SEEN_AT}+"})
            return
        rnd = rng_for(ctx.session.id, "gift")
        results = []
        for i, c in enumerate(story.cast, 1):
            k, m, a = (d[f"c{i}_{r}"].noul or 0 for r in ("kind", "mischief", "amends"))
            verdict = verdict_for(k, m, a)
            style, pid = gift_for(d[f"c{i}_gift"], rnd)
            expected = st["passions"][i - 1] if i - 1 < len(st.get("passions", [])) else None
            close = any(max(x, 1 - x) < CLOSE for x in (k, m) + ((a,) if m >= 0.5 else ()))
            results.append({"name": c.name, "look": c.look, "verdict": verdict, "kind": k, "mischief": m,
                            "amends": a, "seen": seen[i - 1], "style": style, "gift": pid,
                            "gift_p": d[f"c{i}_gift"].confidence, "close": close,
                            "brief": st["briefs"][i - 1] if i - 1 < len(st["briefs"]) else None,
                            "passion": expected})
        st["results"] = results
        st["decisions"] = answers
        lines = [f"{r['name']}: {VERDICTS[r['verdict']]}"
                 + (f", {gift_name(r['style'], r['gift'])}" if r["verdict"] != "naughty" else ", coal")
                 + (" (close call)" if r["close"] else "") for r in results]
        yield Event(message="Santa checked the list twice. " + "; ".join(lines) + ".", state={"gift_check": st})
        yield Event(route="done", output={**public, "route": "verdicts",
                                          "why": "naughty = mischief >= 0.5 and made-it-right < 0.5; "
                                                 "nice = a kind act >= 0.5, or mischief made right"})

    @node(name=f"{p}_finish")
    async def finish(ctx: Context, node_input: Any):
        st = ctx.state["gift_check"]
        story = NiceListStory.model_validate(st["story"])
        results = st["results"]
        matched = sum(1 for r in results if r["brief"] and EXPECTED[r["brief"]] == r["verdict"])
        gifts_ok = sum(1 for r in results if r.get("passion") and
                       (r["style"] == r["passion"] or (r["passion"] == "other" and r["style"] == "scarf")))
        entries = [{"name": r["name"], "look": r["look"], "verdict": r["verdict"],
                    "label": VERDICTS[r["verdict"]], "close": r["close"],
                    "gift": "Coal (for now)" if r["verdict"] == "naughty" else gift_name(r["style"], r["gift"])}
                   for r in results]
        img = await ctx.load_artifact(st["art"]["filename"], version=st["art"]["version"])
        extras = await save_motion(ctx, CHALLENGE, "santas-list.gif", lambda: list_gif(
            entries, title=story.title, banner=img.inline_data.data))
        sheet = await save_output(ctx, CHALLENGE, "santas-list.png", readout_png(
            _readout_rows(st), title=story.title or "Santa's list", kicker="SANTA'S LIST, CHECKED TWICE",
            footer=f"{st['tokens']} input tokens, about ${st['usd']:.5f}, output tokens 0.\n"
                   f"Against the secret briefs: verdicts {matched} of {len(results)}, "
                   f"gifts {gifts_ok} of {len(results)}."), "image/png")
        summary = " ".join(
            f"{e['name']}: {e['label']}, {e['gift'] if e['verdict'] != 'naughty' else 'coal'}." for e in entries)
        art = ArtifactReference(**st["art"])
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=story.title or "Santa's Gift Check",
            description=(story.opening + " " + summary)[:500], artwork=art,
            extra_artifacts=[*extras, sheet, art], image_operations_used=st["attempt"])
        yield Event(message=f"Santa's list is done. Against the secret briefs: verdicts {matched} of "
                            f"{len(results)}, gifts {gifts_ok} of {len(results)}.\nSaved to {describe_saved(CHALLENGE, ctx.session.id, sheet)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": storyteller}),
            (storyteller, illustrator),
            (illustrator, {"made": gift_check}),
            (gift_check, {"redraw": illustrator, "done": finish}),
        ],
    )


def _readout_rows(st: dict) -> list[dict]:
    """One section per character: their verdict and gift, then every probability behind them."""
    story = NiceListStory.model_validate(st["story"])
    d = st["decisions"]
    names = {k: v[0] for k, v in GIFTS.items()} | {"other": "not on the shelf"}
    labels = {"kind": "Kind act for someone else?", "mischief": "Mischief?",
              "amends": "Owned up and made it right?", "seen": "In the picture, mid-deed?"}
    rows: list[dict] = []
    for i, (c, r) in enumerate(zip(story.cast, st["results"]), 1):
        gift = ("coal" if r["verdict"] == "naughty" else "a scarf" if r["gift"] is None
                else _product(r["gift"]).name)
        brief = (f"Secret brief: {VERDICTS[EXPECTED[r['brief']]].lower()}, loves {c.loves}"
                 if r.get("brief") else f"Loves {c.loves}")
        rows.append({"section": f"{c.name}, {c.look}", "heading": f"{c.name.upper()}: "
                     f"{VERDICTS[r['verdict']].upper()} · GIFT: {gift.upper()}", "note": brief})
        for key, label in labels.items():
            a = d[f"c{i}_{key}"]
            bars = sorted([("yes", a["p_yes"]), ("no", 1 - a["p_yes"])], key=lambda b: -b[1])
            rows.append({"label": label, "answer": bars[0][0], "bars": bars, "close": a["confidence"] < CLOSE})
        g = d[f"c{i}_gift"]
        rows.append({"label": "Ideal gift on the shelf", "answer": names.get(g["choice"], g["choice"]),
                     "bars": [(names.get(k, k), v) for k, v in list(g["probabilities"].items())[:3]],
                     "close": g["confidence"] < SHELF_SURE})
    return rows
