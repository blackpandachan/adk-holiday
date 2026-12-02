"""Naughty or Nice Tribunal: Santa's verdict, decided by the Gemini Decisions API.

form -> tribunal (Decisions API) -> nice | naughty | too close: appeal (Decisions API)
     -> gift art or coal art (Nano Banana) -> elf QA (Decisions API on the image, one redo)
     -> Santa's letter (Flash-Lite) -> certificate, Nice-o-Meter GIF, verdict stamp GIF

The point of the workflow is the split of jobs. ``gemini-decision-1`` makes every judgment
(yes/no, pick one, score) with calibrated probabilities and no generated text, for a fraction
of a cent. Those numbers route the ADK graph: which branch draws, whether the case goes to
appeal, whether the picture is redone. The generative models only do what needs generating:
the picture and Santa's letter.
"""
from __future__ import annotations

import json
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import node
from pydantic import BaseModel, ConfigDict, Field

from ..decisions import Decision, DecisionError, Image, choice, score, yes_no
from ..motion import stamp_gif
from ..nice_meter import meter_gif, readout_png
from ..nodes.paid_image import FriendlyStop, generate_artwork
from ..outputs import describe_saved, save_motion, save_output
from ..photos import PhotoSlot, extract_photos, has, load_references, save_photos, state_key
from ..render import GOLD, RED, CardSpec, render_card
from ..review import Product, catalog, reference_part
from ..schemas.contracts import CreationResult, CreativeBrief, LlmOutput
from ..services import get_services
from ..styles import SURPRISE, pick, rng_for
from .common import ModelFor, as_model, default_model_for, make_agent, parse_form

CHALLENGE = "nice_list"

DEFENDANT = PhotoSlot(
    "defendant", "The defendant", "You, your pet or a toy. Appears in the verdict picture and is judged too.",
    "The DEFENDANT: a person, pet or toy. Keep their face, markings and likeness clearly "
    "recognisable, dressed for the holiday.")
EVIDENCE = PhotoSlot(
    "evidence", "Exhibit A", "A photo of the evidence: your desk, the gift you wrapped, the cookie crumbs.",
    "EXHIBIT A: evidence for the tribunal. It is judged, not drawn.")
PHOTO_SLOTS = [DEFENDANT, EVIDENCE]

# The judge sets the tone of every question. The Decisions model reads it as instructions.
JUDGES = {
    "mrs claus": "You are Mrs. Claus: generous, warm, and you count good intentions as much as results.",
    "santa": "You are Santa Claus: fair and jolly, weighing kind acts against mischief evenly.",
    "krampus": "You are Krampus: strict and suspicious, and small mischief still counts.",
    "head elf": "You are the Head Elf of Compliance: you love rules, tidy desks and on-time timesheets.",
}
REINDEER = {
    "dasher": "fast, eager, first to volunteer",
    "dancer": "playful, the life of the party",
    "prancer": "stylish, a little bit extra",
    "vixen": "cheeky and clever, mischief with charm",
    "comet": "brilliant ideas that streak across the sky",
    "cupid": "kind-hearted, looks after everyone",
    "donner": "loud, strong and dependable",
    "blitzen": "lightning fast under pressure",
    "rudolph": "helps others shine, guides the team through fog",
}
ELF_JOBS = {
    "toy_tester": "Toy tester: plays with everything, finds every bug",
    "wrapping": "Wrapping department: perfect corners, endless ribbon",
    "cookie_qa": "Cookie quality assurance: tastes every batch, twice",
    "sleigh_mechanic": "Sleigh mechanic: fixes anything with a wrench and a song",
    "list_keeper": "Keeper of the List: organised, thorough, checks things twice",
    "reindeer_stylist": "Reindeer stylist: antler glitter and hoof polish",
    "cheer_officer": "Chief Cheer Officer: morale, playlists and the office party",
}
EXHIBITS = {
    "good_deeds": "evidence of good deeds: something kind, tidy, generous or helpful",
    "mischief": "evidence of mischief: crumbs, chaos, a prank or a mess",
    "adorable": "nothing incriminating, but it is very cute",
    "festive": "festive decorations, wrapping or holiday spirit",
    "unclear": "the evidence is inconclusive",
}
MERCY = {
    "kindness": "they did something kind for someone else",
    "intentions": "their intentions were good",
    "honesty": "they confessed honestly",
    "cookies": "the cookies were stale anyway",
    "none": "no reason for mercy",
}
SHORT = {"good_deeds": "good deeds", "mischief": "mischief", "adorable": "just adorable", "festive": "festive spirit",
         "unclear": "inconclusive", "kindness": "a kind act", "intentions": "good intentions",
         "honesty": "an honest confession", "cookies": "stale cookies", "none": "no mercy"}
NAUGHTY_LEVELS = ["angelic", "mostly nice", "mischievous", "properly naughty", "coal-worthy"]
SPIRIT_LEVELS = ["full Grinch", "a bit Scrooge", "seasonally adequate", "jolly", "elf-level cheer"]
APPEAL_BAND = (0.35, 0.65)  # P(nice) inside this band goes to Mrs. Claus's appeals court
QA_LOGO_LIMIT = 0.7  # P(visible logo or lettering) at or above this redraws once
VERDICT_TITLES = {"nice": "Officially Nice", "nice_on_appeal": "Nice on Appeal",
                  "naughty": "Naughty (for now)", "naughty_on_appeal": "Naughty, Appeal Denied"}
WRAPS = ["red foil paper with a gold ribbon", "kraft paper and red twine", "green velvet with a white bow",
         "candy-cane striped paper", "midnight blue paper with silver stars"]
BACKDROPS = ["signal red", "deep pine green", "midnight blue", "warm gold", "icy mint"]


class TribunalForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    defendant: str = Field(default="", max_length=40)
    department: str = Field(default="", max_length=60)
    confession: str = Field(default="", max_length=600)
    judge: str = Field(default=SURPRISE, max_length=40)


class SantaLetter(LlmOutput):
    title: str = Field(max_length=60)
    letter: str = Field(max_length=700)
    ps: str = Field(max_length=160)


def _product(pid: str) -> Product:
    return catalog()[pid]


def tribunal_questions(form: dict, has_defendant: bool, has_evidence: bool) -> dict[str, dict]:
    who = form["defendant"] or "the defendant"
    judge = JUDGES[form["judge"]]
    gifts = {p.product_id: f"{p.name}: {p.category}" for p in catalog().values()}
    qs = {
        "nice": yes_no(f"{judge} Based on the confession and any photos, does {who} belong on "
                       "Santa's Nice list this year?",
                       true="mostly kind, generous or helpful this year",
                       false="mostly mischief, chaos or cookie theft this year"),
        "naughtiness": score(f"{judge} How naughty was {who} this year?", NAUGHTY_LEVELS),
        "spirit": score(f"How much holiday spirit does {who} show?", SPIRIT_LEVELS),
        "kind_act": yes_no(f"Did {who} do at least one genuinely kind thing for someone else?"),
        "reindeer": choice(f"Which of Santa's reindeer is {who} most like?", REINDEER),
        "elf_job": choice(f"Which North Pole job would suit {who} best?", ELF_JOBS),
        "gift": choice(f"Which of these shoes would {who} be most delighted to unwrap, "
                       "given their job, hobbies and personality?", gifts),
    }
    if has_evidence:
        qs["exhibit"] = choice("The confession is followed by photos. Looking at the photo marked "
                               "EXHIBIT A, what does it show?", EXHIBITS)
    if has_defendant:
        qs["festive_look"] = yes_no("Looking at the photo marked DEFENDANT, are they wearing or "
                                    "holding something festive?")
    return qs


def case_text(form: dict, has_defendant: bool, has_evidence: bool) -> str:
    lines = [f"DEFENDANT: {form['defendant'] or 'anonymous'}",
             f"DEPARTMENT: {form['department'] or 'unknown'}",
             f"CONFESSION: {form['confession'] or '(they chose to remain silent)'}"]
    photos = [n for n, ok in (("DEFENDANT", has_defendant), ("EXHIBIT A", has_evidence)) if ok]
    if photos:
        lines.append("PHOTOS ATTACHED, IN ORDER: " + ", ".join(photos))
    return "\n".join(lines)


def route_for(p_nice: float) -> str:
    lo, hi = APPEAL_BAND
    return "appeal" if lo < p_nice < hi else ("nice" if p_nice >= hi else "naughty")


def stat(p: float) -> int:
    return max(1, min(99, round(p * 100)))


def gift_prompt(st: dict, product: Product, star: bool, retry: bool) -> str:
    rd = st["reindeer"]
    prompt = (
        f"Joyful holiday product photograph. A {product.name} {product.category} bursts out of an "
        f"open gift box wrapped in {st['wrap']}, gold tissue paper spilling over the edges, on a "
        f"glossy surface against a seamless {st['backdrop']} backdrop. Hard key light and a bright "
        "rim light, a few snowflakes hanging in the air, a tiny brass sleigh bell and a blank "
        f"kraft gift tag on a ribbon. Beside the box stands a small carved wooden figurine of "
        f"{rd.title()} the reindeer ({REINDEER.get(rd, rd)}). Keep the shoe's exact shape: "
        f"{product.silhouette_notes}.")
    if star:
        prompt += (" The DEFENDANT from the attached photo is in the scene, beaming, wearing a "
                   "small elf hat and hugging the gift box.")
    return prompt + _framing(retry)


def coal_prompt(st: dict, product: Product, star: bool, retry: bool) -> str:
    prompt = (
        "Cheeky holiday product photograph. A red knitted stocking hangs from a stone mantel, "
        "overflowing with glittering lumps of coal. Just behind it, on a small velvet cushion "
        f"behind a red velvet rope, sits a {product.name} {product.category}, gleaming and out of "
        f"reach. Warm firelight from below, a seamless {st['backdrop']} wall, pine garland with "
        f"tiny lights. Keep the shoe's exact shape: {product.silhouette_notes}.")
    if star:
        prompt += (" The DEFENDANT from the attached photo stands next to the stocking, looking "
                   "sheepish but hopeful, holding one lump of coal.")
    return prompt + _framing(retry)


def _framing(retry: bool) -> str:
    out = (" Vertical 4:5 frame. Keep the subject in the upper two thirds; the bottom quarter is a "
           "calm, darker area where a title will be printed.")
    if retry:
        out += (" The previous picture had lettering in it: this time the gift tag, box, shoe and "
                "background carry no letters, numbers, logos or symbols of any kind.")
    return out


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, TribunalForm, text_field="confession")
            photos = extract_photos(node_input, PHOTO_SLOTS)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        rnd = rng_for(ctx.session.id, "tribunal")
        judge = form.judge.strip().lower()
        judge = judge if judge in JUDGES else pick(SURPRISE, JUDGES, rnd)
        state: dict[str, Any] = {}
        if photos:
            state[state_key(CHALLENGE)] = await save_photos(ctx, CHALLENGE, photos)
        f = form.model_copy(update={"judge": judge}).model_dump()
        state["tribunal_form"] = f
        state["tribunal"] = {"wrap": rnd.choice(WRAPS), "backdrop": rnd.choice(BACKDROPS), "attempt": 1}
        who = f["defendant"] or "the defendant"
        yield Event(message=f"Court is in session: {judge.title()} presiding over the case of {who}. "
                            "The Decisions API judges first (a fraction of a cent), then 1 image "
                            "(about 3 cents, 7 if the elves redo it).", state=state)
        yield Event(route="ok", output=json.dumps(f))

    async def _decide(text: str, questions: dict, images: list[Image]) -> Decision:
        return await get_services().decider.decide(text=text, questions=questions, images=images)

    async def _photos(ctx: Context) -> list[Image]:
        refs = await load_references(ctx, CHALLENGE, PHOTO_SLOTS)
        return [Image(part.inline_data.data, part.inline_data.mime_type) for part in refs.parts]

    @node(name=f"{p}_tribunal")
    async def tribunal(ctx: Context, node_input: Any):
        f = ctx.state["tribunal_form"]
        star, ev = has(ctx.state, CHALLENGE, "defendant"), has(ctx.state, CHALLENGE, "evidence")
        try:
            d = await _decide(case_text(f, star, ev), tribunal_questions(f, star, ev), await _photos(ctx))
        except DecisionError as e:
            yield Event(message=str(e))
            return
        p_nice = d["nice"].noul or 0.5
        route = route_for(p_nice)
        st = dict(ctx.state["tribunal"])
        st.update(decisions=d.public()["answers"], p_nice=p_nice, verdict=route,
                  reindeer=d["reindeer"].choice, elf_job=d["elf_job"].choice, gift=d["gift"].choice,
                  tokens=d.input_tokens, usd=d.usd)
        word = {"appeal": "too close to call, so the case goes to Mrs. Claus on appeal",
                "nice": "NICE", "naughty": "NAUGHTY"}[route]
        yield Event(message=f"The Nice-o-Meter reads {stat(p_nice)}% nice: {word}.",
                    state={"tribunal": st})
        yield Event(route=route, output={"decisions": d.public(), "labels": option_names(), "route": route,
                                         "why": f"P(nice) = {p_nice:.2f}; the appeal band is "
                                                f"{APPEAL_BAND[0]} to {APPEAL_BAND[1]}"})

    @node(name=f"{p}_appeal")
    async def appeal(ctx: Context, node_input: Any):
        f = ctx.state["tribunal_form"]
        st = dict(ctx.state["tribunal"])
        who = f["defendant"] or "the defendant"
        star, ev = has(ctx.state, CHALLENGE, "defendant"), has(ctx.state, CHALLENGE, "evidence")
        text = (case_text(f, star, ev) + f"\nFIRST HEARING: the Nice-o-Meter read "
                f"{stat(st['p_nice'])}% nice, too close to call.")
        qs = {"nice_on_appeal": yes_no(
                  f"You are Mrs. Claus, hearing {who}'s appeal. In the season of second chances "
                  "you weigh kindness and good intentions above mischief. Should they be on the "
                  "Nice list?"),
              "mercy": choice(f"What is the strongest reason to show {who} mercy?", MERCY)}
        try:
            d = await _decide(text, qs, await _photos(ctx))
        except DecisionError as e:
            yield Event(message=str(e))
            return
        p2 = d["nice_on_appeal"].noul or 0.5
        nice = p2 >= 0.5
        st.update(verdict="nice_on_appeal" if nice else "naughty_on_appeal", p_appeal=p2,
                  mercy=d["mercy"].choice, tokens=st["tokens"] + d.input_tokens, usd=st["usd"] + d.usd,
                  decisions={**st["decisions"], **d.public()["answers"]})
        yield Event(message=f"Mrs. Claus rules {'NICE' if nice else 'NAUGHTY'} on appeal "
                            f"({stat(p2)}% for mercy: {MERCY[d['mercy'].choice]}).",
                    state={"tribunal": st})
        yield Event(route="nice" if nice else "naughty", output={"decisions": d.public(), "labels": option_names(),
                                                                 "route": "nice" if nice else "naughty"})

    def _art_node(kind: str):
        @node(name=f"{p}_{kind}_art")
        async def art(ctx: Context, node_input: Any):
            st = dict(ctx.state["tribunal"])
            product = _product(st["gift"])
            star = has(ctx.state, CHALLENGE, "defendant")
            make = gift_prompt if kind == "gift" else coal_prompt
            prompt = make(st, product, star, retry=st["attempt"] > 1)
            refs = await load_references(ctx, CHALLENGE, [DEFENDANT])
            catalog_ref = reference_part(product)
            if catalog_ref is not None:
                refs.parts.insert(0, catalog_ref)
                refs.labels.insert(0, "The PRODUCT: keep its exact shape, proportions, construction "
                                      "details and materials.")
            brief = CreativeBrief(title=VERDICT_TITLES.get(st["verdict"], "Verdict"),
                                  description=f"{kind} picture", image_prompt=prompt[:2000],
                                  color_palette=[st["backdrop"]], visual_style="holiday product photo",
                                  aspect_ratio="4:5")
            try:
                ref = await generate_artwork(ctx, brief, slot="verdict", attempt=st["attempt"],
                                             challenge_id=CHALLENGE, references=refs)
            except FriendlyStop as e:
                yield Event(message=str(e))
                return
            st["art"] = ref.model_dump()
            st["kind"] = kind
            yield Event(state={"tribunal": st})
            yield Event(route="made", output={"image": ref.filename, "version": ref.version,
                                              "attempt": st["attempt"], "gift": product.name})
        return art

    gift_art, coal_art = _art_node("gift"), _art_node("coal")

    @node(name=f"{p}_elf_qa")
    async def elf_qa(ctx: Context, node_input: Any):
        st = dict(ctx.state["tribunal"])
        product = _product(st["gift"])
        ref = st["art"]
        img = await ctx.load_artifact(ref["filename"], version=ref["version"])
        scene = ("a shoe coming out of an open gift box" if st["kind"] == "gift"
                 else "a stocking full of coal with a shoe behind it")
        qs = {"lettering": yes_no("Does the image contain any visible brand logo, wordmark, letters, "
                                  "numbers or readable text anywhere: on the shoe, box, tag or background?"),
              "on_brief": yes_no(f"Does the image clearly show {scene}?"),
              "festive": score("How festive does this image feel?",
                               ["not festive", "a little festive", "festive", "extremely festive"])}
        try:
            d = await get_services().decider.decide(
                text=f"A holiday picture of a {product.name} ({product.category}).", questions=qs,
                images=[Image(img.inline_data.data, img.inline_data.mime_type)])
        except DecisionError as e:  # QA is a nice-to-have: carry on without it
            st["qa"] = {"skipped": str(e)}
            yield Event(state={"tribunal": st})
            yield Event(route="ok", output=_letter_input(ctx.state, st))
            return
        logo = d["lettering"].noul or 0.0
        redo = st["attempt"] == 1 and (logo >= QA_LOGO_LIMIT or (d["on_brief"].noul or 1) < 0.3)
        st.update(qa=d.public()["answers"], tokens=st["tokens"] + d.input_tokens, usd=st["usd"] + d.usd)
        if redo:
            st["attempt"] = 2
            yield Event(message=f"Frost spotted lettering in the picture ({stat(logo)}% sure). "
                                "One redraw, without it.", state={"tribunal": st})
            yield Event(route=f"redo_{st['kind']}", output={"decisions": d.public(), "route": "redo"})
            return
        yield Event(state={"tribunal": st})
        yield Event(route="ok", output={"decisions": d.public(), "route": "ok",
                                        "letter_brief": _letter_input(ctx.state, st)})

    letter = make_agent(
        f"{p}_letter", role="copywriter", model_for=model_for, output_schema=SantaLetter,
        instruction=(
            "You are Tinsel, Santa's personal correspondent. The user message holds a tribunal "
            "verdict. Its numbers come from a decision model with calibrated probabilities. Write "
            "Santa's official letter to the defendant (at most 70 words, second person): the "
            "verdict, two of the numbers said playfully (\"my Nice-o-Meter read 83 percent\"), "
            "the reindeer they are most like and their North Pole job. If the verdict is nice, "
            "they get the gift shoe; if naughty, coal for now and one specific, funny way to earn "
            "the gift by next year. Warm, funny, inclusive, never mean, no sarcasm about "
            "appearance. title: at most 6 words. ps: one short postscript line."),
    )

    @node(name=f"{p}_finish")
    async def finish(ctx: Context, node_input: Any):
        st = ctx.state["tribunal"]
        f = ctx.state["tribunal_form"]
        note = as_model(node_input, SantaLetter)
        product = _product(st["gift"])
        verdict = st["verdict"]
        nice = verdict.startswith("nice")
        img = await ctx.load_artifact(st["art"]["filename"], version=st["art"]["version"])
        art = img.inline_data.data
        dec = st["decisions"]
        p_final = st.get("p_appeal", st["p_nice"])
        who = f["defendant"] or "The Defendant"
        reindeer = st["reindeer"].title()
        job = ELF_JOBS[st["elf_job"]].split(":")[0]
        body = (f"Most like {reindeer}. North Pole job: {job}. "
                + (f"Gift: {product.name}." if nice else f"Coal now, {product.name} next year?"))
        png = render_card(art, CardSpec(
            title=VERDICT_TITLES[verdict],
            subtitle=f"{who}" + (f" - {f['department']}" if f["department"] else ""),
            body=body,
            stats=[("NICE", stat(p_final)), ("SPIRIT", stat((dec["spirit"]["score"] or 0) / 4)),
                   ("KINDNESS", stat(dec["kind_act"]["p_yes"])),
                   ("MISCHIEF", stat((dec["naughtiness"]["score"] or 0) / 4))],
            footer=f"Judged by {f['judge'].title()} with gemini-decision-1. Checked twice.",
            frame=GOLD if nice else RED, badge=f"{stat(p_final)}% nice", kicker="Nice List Tribunal",
        ))
        card = await save_output(ctx, CHALLENGE, "certificate.png", png, "image/png")
        extras = []
        extras += await save_motion(ctx, CHALLENGE, "nice-o-meter.gif", lambda: meter_gif(
            st["p_nice"], verdict, p_appeal=st.get("p_appeal"), name=who))
        extras += await save_motion(ctx, CHALLENGE, "verdict-stamp.gif",
                                    lambda: stamp_gif(art, "NICE!" if nice else "COAL"))
        rows = _readout_rows(st)
        readout = await save_output(ctx, CHALLENGE, "readout.png", readout_png(
            rows, title=f"Case of {who}", footer=f"{st['tokens']} input tokens, about "
                                                f"${st['usd']:.5f}. Output tokens: 0."), "image/png")
        from ..schemas.contracts import ArtifactReference
        result = CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=note.title,
            description=_letter_text(note), artwork=card,
            extra_artifacts=[*extras, readout, ArtifactReference(**st["art"])],
            image_operations_used=st["attempt"])
        yield Event(message=f"Verdict delivered: {VERDICT_TITLES[verdict]}.\nSaved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, card)}")
        yield Event(output=result.model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": tribunal}),
            (tribunal, {"nice": gift_art, "naughty": coal_art, "appeal": appeal}),
            (appeal, {"nice": gift_art, "naughty": coal_art}),
            (gift_art, {"made": elf_qa}),
            (coal_art, {"made": elf_qa}),
            (elf_qa, {"ok": letter, "redo_gift": gift_art, "redo_coal": coal_art}),
            (letter, finish),
        ],
    )


def _letter_text(note: SantaLetter, limit: int = 500) -> str:
    """Letter plus P.S. within the result's 500 characters: trim the letter at a sentence."""
    ps = f"\nP.S. {note.ps}"[:160]
    body = note.letter.strip()
    if len(body) + len(ps) > limit:
        cut = body[: limit - len(ps)]
        body = cut[: cut.rfind(". ") + 1] if ". " in cut else cut[:-1] + "…"
    return body + ps


def _letter_input(state, st: dict) -> str:
    f = state["tribunal_form"]
    product = _product(st["gift"])
    d = st["decisions"]
    return json.dumps({
        "defendant": f["defendant"] or "the defendant", "department": f["department"],
        "confession": f["confession"], "judge": f["judge"], "verdict": VERDICT_TITLES[st["verdict"]],
        "nice_meter_percent": stat(st["p_nice"]),
        "appeal_percent": stat(st["p_appeal"]) if "p_appeal" in st else None,
        "mercy_reason": MERCY.get(st.get("mercy", ""), None),
        "naughtiness": d["naughtiness"]["level"], "holiday_spirit": d["spirit"]["level"],
        "kind_act_percent": stat(d["kind_act"]["p_yes"]),
        "reindeer": f"{st['reindeer']} ({REINDEER[st['reindeer']]})",
        "reindeer_percent": stat(d["reindeer"]["confidence"]),
        "north_pole_job": ELF_JOBS[st["elf_job"]], "gift_shoe": product.name,
        "exhibit_a": EXHIBITS.get((d.get("exhibit") or {}).get("choice") or "", None),
    })


def option_names() -> dict[str, str]:
    """Display names for every option key the tribunal can answer with."""
    return {**{k: k.title() for k in REINDEER}, **{k: v.split(":")[0] for k, v in ELF_JOBS.items()},
            **{p.product_id: p.name for p in catalog().values()}, **SHORT}


def _readout_rows(st: dict) -> list[dict]:
    """Every judgment as a labelled bar row for the readout sheet."""
    d = st["decisions"]
    labels = {"nice": "On the Nice list?", "naughtiness": "Naughtiness", "spirit": "Holiday spirit",
              "kind_act": "A genuinely kind act?", "reindeer": "Reindeer twin", "elf_job": "North Pole job",
              "gift": "Gift", "exhibit": "Exhibit A shows", "festive_look": "Dressed festive?",
              "nice_on_appeal": "Nice on appeal?", "mercy": "Grounds for mercy"}
    names = option_names()
    rows = []
    for key, label in labels.items():
        a = d.get(key)
        if not a:
            continue
        if a["type"] == "noul":
            rows.append(_yes_no_row(label, a["p_yes"]))
        else:
            top = a.get("choice") or a.get("level")
            rows.append({"label": label, "answer": names.get(top, top),
                         "bars": [(names.get(k, k), v) for k, v in list(a["probabilities"].items())[:3]]})
    qa = st.get("qa") or {}
    if "lettering" in qa:
        rows.append(_yes_no_row("Elf QA: lettering in the picture?", qa["lettering"]["p_yes"]))
    return rows


def _yes_no_row(label: str, p: float) -> dict:
    bars = sorted([("yes", p), ("no", 1 - p)], key=lambda b: -b[1])
    return {"label": label, "answer": bars[0][0], "bars": bars}
