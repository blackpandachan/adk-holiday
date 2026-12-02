"""Snowball Showdown: a best-of-three card battle with a looping graph and a human in it.

intake -> call -> (you: RequestInput | rival: coach agent) -> resolve -> commentator
       -> scoreboard -> "next" back to call (a cycle), or "final" -> finale

You call rounds 1 and 3, the rival calls round 2. Each round compares the called stat plus a
snow-flurry roll (1-12), +8 when your house beats theirs, and +15 if you play your special
(once per match). Rounds are resolved by plain Python (seeded, so replays are identical);
the models only pick the rival's stat, talk trash and commentate. No images: the replay
GIF and result card are drawn locally, so a match costs a few text calls (well under a cent).

Opponents: the four North Pole Bosses (krampus, jack_frost, the_yeti, befana), any card
in your binder (say, one a coworker traded you), or "random".
"""
from __future__ import annotations

import json
import random
from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, ConfigDict, Field

from ..cards import binder
from ..cards.bosses import BOSSES, boss_card, boss_png
from ..cards.fx import showdown_gif, showdown_still
from ..cards.game import (HOUSES, ROUNDS, STAT_LABELS, STATS, CardRecord, RoundResult, beats,
                          caller_for, match_winner, normalise_stat, resolve_round,
                          rival_fallback_pick)
from ..outputs import describe_saved, save_output
from ..schemas.contracts import CreationResult, LlmOutput
from .common import ModelFor, as_model, default_model_for, extract_upload, make_agent, parse_form

CHALLENGE = "snowball_showdown"


class ShowdownForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_id: str = Field(default="", max_length=40)  # empty: your strongest card
    opponent: str = Field(default="random", max_length=40)  # boss id, binder card id or random
    description: str = Field(default="", max_length=500)  # adk web free text, e.g. "krampus"


class RivalCall(LlmOutput):
    stat: str = Field(max_length=40)
    use_special: bool = False
    taunt: str = Field(max_length=160)


class Commentary(LlmOutput):
    line: str = Field(max_length=240)


def _load(card_id: str) -> tuple[CardRecord, bytes] | None:
    if card_id.startswith("boss-") and card_id[5:] in BOSSES:
        return boss_card(card_id[5:]), boss_png(card_id[5:])
    if card_id in BOSSES:
        return boss_card(card_id), boss_png(card_id)
    card = binder.get_card(card_id)
    if card is None:
        return None
    f = binder.card_file(card_id)
    return (card, f.read_bytes()) if f.exists() else None


def _strongest(exclude: str = "") -> str | None:
    cards = [c for c in binder.load()["cards"].values() if c["card_id"] != exclude]
    return max(cards, key=lambda c: sum(c["stats"].values()))["card_id"] if cards else None


def parse_call(reply: Any) -> tuple[str | None, bool, bool]:
    """(stat, special, forfeit) from 'aim', 'speed special', 'gift wrapping!' or {'stat':..}."""
    if isinstance(reply, dict):
        if set(reply) == {"result"}:
            reply = reply["result"]
        else:
            stat = normalise_stat(str(reply.get("stat") or ""))
            return stat, bool(reply.get("special")), bool(reply.get("forfeit"))
    text = str(reply or "").strip().lower()
    if text in ("forfeit", "cancel", "quit"):
        return None, False, True
    special = "special" in text or text.endswith("!")
    text = text.replace("special", "").replace("!", "").replace("+", " ").strip()
    stat = normalise_stat(text) or next((normalise_stat(w) for w in text.split() if normalise_stat(w)), None)
    return stat, special, False


def _you(ctx) -> CardRecord:
    return CardRecord.model_validate(ctx.state["sd_you"])


def _rival(ctx) -> CardRecord:
    return CardRecord.model_validate(ctx.state["sd_rival"])


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, ShowdownForm)
            upload = extract_upload(node_input)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        words = form.description.strip().lower().replace(" ", "_")
        if words in BOSSES or words == "random":
            form = form.model_copy(update={"opponent": words})
        # Your card: an attached card file, the one you named, your strongest, or a borrowed boss.
        you = None
        if upload is not None:
            try:
                card, _ = binder.import_card(upload.inline_data.data)
                you = _load(card.card_id)
            except ValueError as e:
                yield Event(message=f"{e} Nothing was spent.", route="invalid")
                return
        rnd = random.Random(ctx.session.id)
        if you is None:
            cid = form.card_id or _strongest() or ""
            you = _load(cid) if cid else None
            if you is None and form.card_id:
                yield Event(message=f"No card '{form.card_id}' in your binder. Nothing was spent.",
                            route="invalid")
                return
        borrowed = you is None
        opp = form.opponent.strip().lower() or "random"
        if opp == "random":
            pool = [f"boss-{b}" for b in BOSSES] + [c for c in binder.load()["cards"]
                                                    if not you or c != you[0].card_id]
            opp = rnd.choice(pool)
        rival = _load(opp)
        if rival is None:
            yield Event(message=(f"Unknown opponent '{form.opponent}'. Pick a boss "
                                 f"({', '.join(BOSSES)}), a card id from your binder, or random. "
                                 "Nothing was spent."), route="invalid")
            return
        if borrowed:  # empty binder: borrow a boss card that isn't the rival
            you = _load(rnd.choice([f"boss-{b}" for b in BOSSES if f"boss-{b}" != rival[0].card_id]))
        yc, rc = you[0], rival[0]
        if yc.card_id == rc.card_id:
            yield Event(message="A card can't battle itself. Pick another opponent.", route="invalid")
            return
        await save_output(ctx, CHALLENGE, "you.png", you[1], "image/png")
        await save_output(ctx, CHALLENGE, "rival.png", rival[1], "image/png")
        edge = (f" {yc.house} {HOUSES[yc.house]['verb']} {rc.house}: you get +8 every round." if beats(yc.house, rc.house)
                else f" {rc.house} {HOUSES[rc.house]['verb']} {yc.house}: they get +8 every round." if beats(rc.house, yc.house)
                else "")
        yield Event(
            message=(f"SNOWBALL SHOWDOWN! {'(Borrowing ' + yc.name + ' until you open a pack.) ' if borrowed else ''}"
                     f"{yc.rarity} {yc.name} ({yc.house}) vs {rc.rarity} {rc.name} ({rc.house}). "
                     f"Best of {ROUNDS}.{edge}"),
            state={"sd_you": yc.model_dump(), "sd_rival": rc.model_dump(), "sd_round": 1,
                   "sd_rounds": [], "sd_lines": [], "sd_you_special": True,
                   "sd_rival_special": True, "sd_asks": 0, "sd_borrowed": borrowed},
        )
        yield Event(output=json.dumps({"you": yc.name, "rival": rc.name}), route="ok")

    @node(name=f"{p}_call", rerun_on_resume=True)
    def call(ctx: Context, node_input: Any):
        n = int(ctx.state["sd_round"])
        you, rival = _you(ctx), _rival(ctx)
        if caller_for(n) == "rival":
            b = BOSSES.get(rival.card_id.removeprefix("boss-"), {})
            yield Event(output=json.dumps({
                "round": n, "your_card": {"name": rival.name, "house": rival.house, "stats": rival.stats,
                                          "special": rival.special},
                "special_left": ctx.state["sd_rival_special"],
                "opponent": {"name": you.name, "house": you.house, "rarity": you.rarity},
                "score": _score(ctx), "voice": b.get("taunt_style", "a competitive coworker"),
            }), route="rival")
            return
        asks = int(ctx.state.get("sd_asks", 0))
        iid = f"sd_call_{n}_{asks}"
        reply = ctx.resume_inputs.get(iid)
        if reply is None:
            stats = ", ".join(f"{STAT_LABELS[s].lower()} {you.stats[s]}" for s in STATS)
            special = (" Add 'special' to play your special for +15 (once per match)."
                       if ctx.state["sd_you_special"] else "")
            yield RequestInput(
                interrupt_id=iid,
                message=(f"Round {n} of {ROUNDS}, your call ({_score(ctx)}). {you.name}: {stats}. "
                         f"{rival.name} is a {rival.rarity} from {rival.house} House.{special} "
                         "Reply with a stat: spirit, speed, wrapping or aim."),
                payload={"round": n, "stats": you.stats, "special_left": ctx.state["sd_you_special"],
                         "rival": {"name": rival.name, "house": rival.house, "rarity": rival.rarity},
                         "choices": STATS},
            )
            return
        stat, special, forfeit = parse_call(reply)
        if forfeit:
            yield Event(message="You threw in the towel. Nothing was spent.", route="forfeit")
            return
        if stat is None:
            if asks >= 2:
                stat = max(STATS, key=lambda s: you.stats[s])
                yield Event(message=f"I'll call your best stat for you: {STAT_LABELS[stat]}.")
            else:
                yield Event(state={"sd_asks": asks + 1},
                            message="That's not a stat. Try spirit, speed, wrapping or aim.")
                yield RequestInput(interrupt_id=f"sd_call_{n}_{asks + 1}",
                                   message="Reply with spirit, speed, wrapping or aim (add 'special' for +15).",
                                   payload={"round": n, "stats": you.stats, "choices": STATS})
                return
        yield Event(output={"by": "you", "stat": stat, "special": special and ctx.state["sd_you_special"]},
                    state={"sd_asks": 0}, route="called")

    coach = make_agent(
        f"{p}_rival_coach", role="copywriter", model_for=model_for, output_schema=RivalCall,
        instruction=(
            "You play the rival card in Snowball Showdown, a friendly office card game. The user "
            "message has your card's stats, whether your one-use special (+15) is left, the "
            "opponent and the score. Pick the stat most likely to win this round (one of "
            "festive_spirit, sleigh_speed, gift_wrapping, snowball_aim), decide whether to use the "
            "special (save it unless the round matters), and write one short, playful taunt in "
            "the 'voice' given. Office-safe, never mean about people."
        ),
    )

    @node(name=f"{p}_resolve")
    def resolve(ctx: Context, node_input: Any):
        n = int(ctx.state["sd_round"])
        you, rival = _you(ctx), _rival(ctx)
        taunt = ""
        if isinstance(node_input, dict) and node_input.get("by") == "you":
            stat, ys, rs = node_input["stat"], bool(node_input["special"]), False
            # The rival answers a big play with its own special in a deciding round.
            if ys and ctx.state["sd_rival_special"] and _rival_needs_it(ctx):
                rs = True
            caller = "you"
        else:
            try:
                call_ = as_model(node_input, RivalCall)
                stat = normalise_stat(call_.stat) or rival_fallback_pick(rival, False)[0]
                rs, taunt = call_.use_special and ctx.state["sd_rival_special"], call_.taunt
            except ValueError:
                stat, rs = rival_fallback_pick(rival, ctx.state["sd_rival_special"])
            ys, caller = False, "rival"
        r = resolve_round(n, caller, stat, you, rival, ys, rs, ctx.session.id)
        rounds = [*ctx.state["sd_rounds"], r.model_dump()]
        state = {"sd_rounds": rounds, "sd_round": n + 1,
                 "sd_you_special": ctx.state["sd_you_special"] and not ys,
                 "sd_rival_special": ctx.state["sd_rival_special"] and not rs}
        verdict = {"you": f"{you.name} wins it", "rival": f"{rival.name} wins it", "draw": "a draw"}[r.winner]
        msg = (f"{'💬 ' + rival.name + ': “' + taunt + '” ' if taunt else ''}Round {n}, "
               f"{STAT_LABELS[stat]}: {you.name} {r.you_total} "
               f"({r.you_base} + {r.you_roll} flurry{' + 8 house' if r.you_edge else ''}{' + 15 special' if r.you_special else ''}) "
               f"vs {rival.name} {r.rival_total} "
               f"({r.rival_base} + {r.rival_roll} flurry{' + 8 house' if r.rival_edge else ''}{' + 15 special' if r.rival_special else ''}): {verdict}!")
        yield Event(message=msg, state=state)
        yield Event(output=json.dumps({"round": r.model_dump(), "you": you.name, "rival": rival.name,
                                       "you_card": you.archetype, "rival_card": rival.archetype,
                                       "taunt": taunt}))

    commentator = make_agent(
        f"{p}_commentator", role="copywriter", model_for=model_for, output_schema=Commentary,
        instruction=(
            "You are Frost, the over-excited sports commentator of Snowball Showdown. The user "
            "message is one round's result (totals include a snow-flurry roll, house bonus and "
            "specials). Write ONE punchy play-by-play line (max 30 words) like live TV sports "
            "commentary with a festive pun, naming both cards. Office-safe and kind."
        ),
    )

    @node(name=f"{p}_scoreboard")
    def scoreboard(ctx: Context, node_input: Any):
        try:
            line = as_model(node_input, Commentary).line
        except ValueError:
            line = ""
        rounds = [RoundResult.model_validate(r) for r in ctx.state["sd_rounds"]]
        lines = [*ctx.state.get("sd_lines", []), line]
        wins = sum(r.winner == "you" for r in rounds)
        losses = sum(r.winner == "rival" for r in rounds)
        need = ROUNDS // 2 + 1
        done = wins >= need or losses >= need or len(rounds) >= ROUNDS
        yield Event(message=f"🎙️ Frost: {line} [{wins}-{losses}]" if line else f"[{wins}-{losses}]",
                    state={"sd_lines": lines})
        yield Event(output=json.dumps({"wins": wins, "losses": losses}), route="final" if done else "next")

    @node(name=f"{p}_finale")
    async def finale(ctx: Context, node_input: Any):
        you, rival = _you(ctx), _rival(ctx)
        rounds = [RoundResult.model_validate(r) for r in ctx.state["sd_rounds"]]
        winner = match_winner(rounds, you, rival)
        wins = sum(r.winner == "you" for r in rounds)
        losses = sum(r.winner == "rival" for r in rounds)
        ya = await ctx.load_artifact("you.png")
        ra = await ctx.load_artifact("rival.png")
        args = (ya.inline_data.data, ra.inline_data.data, you, rival, rounds, winner)
        gif = await save_output(ctx, CHALLENGE, "showdown.gif", showdown_gif(*args), "image/gif")
        still = await save_output(ctx, CHALLENGE, "showdown.png", showdown_still(*args), "image/png")
        boss = rival.card_id.removeprefix("boss-") if rival.boss else None
        badges = binder.record_battle(you.card_id, rival.card_id, rival.name, winner,
                                      f"{wins}-{losses}", boss)
        extra = ""
        if winner == "you" and rival.boss and binder.get_card(rival.card_id) is None:
            from ..cards.fx import holo_for, reveal_gif

            png = boss_png(boss)
            binder.add_card(rival, png, holo=holo_for(png, rival.rarity),
                            reveal=reveal_gif(png, rival.rarity), source="boss win")
            extra = f" You won {rival.name}'s {rival.rarity} card for your binder!"
        headline = {"you": f"{you.name} wins the Snowball Showdown {wins}-{losses}!",
                    "rival": f"{rival.name} takes it {losses}-{wins}. Rematch?",
                    "draw": "Snowed in: it's a draw!"}[winner]
        badge_txt = f" New badge: {', '.join(badges)}." if badges else ""
        yield Event(message=f"{headline}{extra}{badge_txt}\nReplay saved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, gif)}")
        yield Event(output=CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=headline[:80],
            description=" ".join(x for x in ctx.state.get("sd_lines", []) if x)[:500] or headline,
            artwork=gif, extra_artifacts=[still], image_operations_used=0,
        ).model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": call}),
            (call, {"called": resolve, "rival": coach}),  # "forfeit" ends the match
            (coach, resolve),
            (resolve, commentator, scoreboard),
            (scoreboard, {"next": call, "final": finale}),  # the loop back is a routed edge
        ],
    )


def _score(ctx) -> str:
    rounds = ctx.state.get("sd_rounds", [])
    w = sum(r["winner"] == "you" for r in rounds)
    l = sum(r["winner"] == "rival" for r in rounds)
    return f"you {w}, rival {l}"


def _rival_needs_it(ctx) -> bool:
    rounds = ctx.state.get("sd_rounds", [])
    return sum(r["winner"] == "you" for r in rounds) >= 1
