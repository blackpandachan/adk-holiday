"""Snowball Showdown: 3 v 3 card battles, and the four-boss North Pole Gauntlet.

intake -> turn (you: RequestInput) -> rival coach (agent) -> resolve
       -> "next" back to turn (a loop) | "gift" -> gift (RequestInput) -> turn | "over"
       -> commentator -> finale

Each turn you pick one move for your active card: Throw a snowball, use its once-per-fight
Ability, or switch to a bench card. The rival's AI coach picks its move at the same time.
Switches go first, then the card with more Dash throws first. Damage is the card's Throw,
x1.5 when its house beats the target's house, with a 1 in 10 critical. A card whose Cheer hits
0 is snowed under; snow all three rival cards to win. Turns are resolved by plain, seeded
Python, so replays match; the models only coach the rival, taunt and commentate. No images:
a full match costs a few text calls (well under a cent).

Modes: friendly (a wild team, a boss and its two minions, or the traded cards in your binder)
earns XP and up to 3 pack tickets a day; the Gauntlet is four boss fights in a row with a
gift between fights, a ticket per boss beaten, and each boss's Secret card the first time.
"""
from __future__ import annotations

import copy
import json
import random
from typing import Any, Literal

from google.adk import Context, Event, Workflow
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, ConfigDict, Field

from ..cards import binder
from ..cards.bosses import BOSSES, boss_card
from ..cards.fx import render_record, showdown_gif
from ..cards.game import (GIFTS, HOUSES, CardRecord, active, alive, apply_gift, beats,
                          can_use_ability, damage_preview, fight_winner, legal_moves, next_fight,
                          parse_move, resolve_turn, rival_fallback, side)
from ..cards.sets import ABILITIES, LEGENDS
from ..outputs import describe_saved, save_output
from ..schemas.contracts import CreationResult, LlmOutput
from .common import ModelFor, as_model, default_model_for, extract_upload, make_agent, parse_form

CHALLENGE = "snowball_showdown"
TEAM = 3
MAX_TURNS = 40  # per fight; then the side with more Cheer left wins on points


class ShowdownForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["friendly", "gauntlet"] = "friendly"
    team: str = Field(default="", max_length=200)  # up to 3 card ids, comma separated; empty: your best
    opponent: str = Field(default="random", max_length=40)  # random (wild), a boss id, or binder
    description: str = Field(default="", max_length=500)  # adk web free text, e.g. "krampus"


class RivalMove(LlmOutput):
    move: str = Field(max_length=20)  # throw, ability or switch
    switch_to: int = Field(default=-1, ge=-1, le=TEAM - 1)  # team index for a switch
    taunt: str = Field(default="", max_length=160)


class Commentary(LlmOutput):
    line: str = Field(max_length=280)


# ---------------------------------------------------------------- teams


def _boss_team(boss_id: str) -> list[CardRecord]:
    b = BOSSES[boss_id]
    minions = [binder.mint_legend(m, card_id=f"{boss_id}-crew-{i}") for i, m in enumerate(b["minions"])]
    return [*minions, boss_card(boss_id)]


def _wild_team(rnd: random.Random, near: float) -> list[CardRecord]:
    """Three set creatures whose Rating is close to your team's, so a friendly is fair."""
    pool = sorted(LEGENDS, key=lambda k: abs(LEGENDS[k]["rating"] - near) + rnd.random() * 6)
    pool = [k for k in pool if LEGENDS[k]["rarity"] != "Mythic"][:7]
    return [binder.mint_legend(k, card_id=f"wild-{i}") for i, k in enumerate(rnd.sample(pool, TEAM))]


def _loaners(rnd: random.Random, n: int) -> list[CardRecord]:
    commons = [k for k, v in LEGENDS.items() if v["rarity"] in ("Common", "Rare")]
    return [binder.mint_legend(k, card_id=f"loan-{i}") for i, k in enumerate(rnd.sample(commons, n))]


def _png(card: CardRecord) -> bytes:
    f = binder.card_file(card.card_id)
    if binder.get_card(card.card_id) and f.exists():
        return f.read_bytes()
    return render_record(binder.art_for(card), card)


def _side_view(s: dict) -> dict:
    team = []
    for f in s["team"]:
        ab = ABILITIES[f["ability"]]
        team.append({**{k: f[k] for k in ("card_id", "legend_id", "name", "house", "rarity", "rating", "level",
                                          "cheer", "max", "throw", "dash", "ability", "ko", "boss")},
                     "ability_name": ab["name"], "ability_text": ab["text"],
                     "uses_left": max(0, s["ability_uses"] - f["uses"]), "throw_mod": f["throw_mod"]})
    return {"active": s["active"], "boost": s["boost"], "dash_boost": s["dash_boost"], "team": team}


def board(ctx_state, last: list[dict] | None = None) -> dict:
    st = ctx_state["sd_state"]
    you_hit = damage_preview(st["you"], st["rival"])
    their_hit = damage_preview(st["rival"], st["you"])
    return {
        "mode": ctx_state["sd_mode"], "fight": st["fight"], "fights": ctx_state["sd_fights"],
        "turn": st["turn"], "rival_name": ctx_state["sd_rival_name"],
        "you": _side_view(st["you"]), "rival": _side_view(st["rival"]),
        "preview": {"you": you_hit, "rival": their_hit},
        "moves": legal_moves(st["you"]), "log": last or [],
        "beaten": ctx_state.get("sd_beaten", []),
    }


def _describe_moves(st: dict) -> str:
    me, foe = st["you"], st["rival"]
    a = active(me)
    hit = damage_preview(me, foe)
    parts = [f"throw (about {hit['damage']} damage{', super effective' if hit['super'] else ''})"]
    if can_use_ability(me):
        ab = ABILITIES[a["ability"]]
        parts.append(f"ability ({ab['name']}: {ab['text']})")
    bench = [f"switch {i + 1} ({me['team'][i]['name']})" for i in alive(me) if i != me["active"]]
    return ", ".join(parts + bench)


def _ko_list(st: dict) -> list[tuple[str, int]]:
    return [(w, i) for w in ("you", "rival") for i, f in enumerate(st[w]["team"]) if f["ko"]]


# ---------------------------------------------------------------- the graph


def build(model_for: ModelFor = default_model_for, name: str = CHALLENGE) -> Workflow:
    p = name

    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, ShowdownForm)
            upload = extract_upload(node_input)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        words = form.description.strip().lower().replace("-", "_")
        if "gauntlet" in words:
            form = form.model_copy(update={"mode": "gauntlet"})
        for b in BOSSES:
            if b in words.replace(" ", "_") or BOSSES[b]["name"].lower() in words:
                form = form.model_copy(update={"opponent": b})
        rnd = random.Random(f"showdown/{ctx.session.id}")

        # Your team: an attached card file, the ids you named, then your best cards.
        chosen: list[CardRecord] = []
        if upload is not None:
            try:
                card, _, _ = binder.import_card(upload.inline_data.data)
                chosen.append(card)
            except ValueError as e:
                yield Event(message=f"{e} Nothing was spent.", route="invalid")
                return
        for cid in [c.strip() for c in form.team.split(",") if c.strip()]:
            card = binder.get_card(cid)
            if card is None:
                yield Event(message=f"No card '{cid}' in your binder. Nothing was spent.", route="invalid")
                return
            if all(c.card_id != cid for c in chosen):
                chosen.append(card)
        if len(chosen) > TEAM:
            yield Event(message=f"A team has {TEAM} cards; you picked {len(chosen)}.", route="invalid")
            return
        opp = (form.opponent or "random").strip().lower()
        mine = sorted(binder.all_cards(), key=lambda c: c.rating, reverse=True)
        rival_pool: list[CardRecord] = []
        if opp == "binder":  # the cards coworkers traded you play against your own
            traded = [c for c in mine if len(c.owners) > 1 and all(c.card_id != x.card_id for x in chosen)]
            rival_pool = traded[:TEAM] if len(traded) >= TEAM else []
            if not rival_pool:
                yield Event(message="You need three traded cards in your binder to play them. "
                                    "Facing a wild team instead.")
                opp = "random"
        taken = {c.card_id for c in chosen} | {c.card_id for c in rival_pool}
        for c in mine:
            if len(chosen) >= TEAM:
                break
            if c.card_id not in taken:
                chosen.append(c)
                taken.add(c.card_id)
        loaned = TEAM - len(chosen)
        if loaned:
            chosen += _loaners(rnd, loaned)
        near = sum(c.rating for c in chosen) / TEAM

        if form.mode == "gauntlet":
            queue = list(BOSSES)
            rival_cards = _boss_team(queue[0])
            rival_name, fights = BOSSES[queue[0]]["name"], len(queue)
        elif opp in BOSSES:
            queue, rival_cards, rival_name, fights = [opp], _boss_team(opp), BOSSES[opp]["name"], 1
        elif opp == "binder":
            queue, rival_cards, rival_name, fights = [], rival_pool, "Your trade pile", 1
        elif opp in ("random", "wild", ""):
            queue, rival_cards, rival_name, fights = [], _wild_team(rnd, near), "A wild team", 1
        else:
            yield Event(message=(f"Unknown opponent '{form.opponent}'. Pick random, binder or a boss "
                                 f"({', '.join(BOSSES)}). Nothing was spent."), route="invalid")
            return

        st = {"you": side(chosen), "rival": side(rival_cards), "turn": 1, "fight": 1}
        for i, c in enumerate(chosen):
            await save_output(ctx, CHALLENGE, f"you-{i + 1}.png", _png(c), "image/png")
        for i, c in enumerate(rival_cards):
            await save_output(ctx, CHALLENGE, f"rival-{i + 1}.png", _png(c), "image/png")
        state = {"sd_state": st, "sd_mode": form.mode, "sd_queue": queue, "sd_fights": fights,
                 "sd_rival_name": rival_name, "sd_beaten": [], "sd_asks": 0, "sd_taunts": [],
                 "sd_events": [], "sd_ko_order": [],
                 "sd_you_cards": [c.model_dump() for c in chosen],
                 "sd_rival_cards": [c.model_dump() for c in rival_cards],
                 "sd_loaned": loaned, "sd_forfeit": False}
        team_txt = ", ".join(f"{c.name} ({HOUSES[c.house]['glyph']} {c.rating})" for c in chosen)
        rival_txt = ", ".join(f"{c.name} ({HOUSES[c.house]['glyph']} {c.rating})" for c in rival_cards)
        head = ("THE NORTH POLE GAUNTLET! Four bosses in a row, a gift after each win. "
                if form.mode == "gauntlet" else "SNOWBALL SHOWDOWN! ")
        loan = (f" (Borrowing {loaned} starter card{'s' * (loaned > 1)} until your binder has three.)"
                if loaned else "")
        yield Event(message=f"{head}Your team: {team_txt}{loan}. vs {rival_name}: {rival_txt}.", state=state)
        yield Event(output=json.dumps({"you": [c.name for c in chosen], "rival": [c.name for c in rival_cards],
                                       "mode": form.mode}), route="ok")

    @node(name=f"{p}_turn", rerun_on_resume=True)
    def turn(ctx: Context, node_input: Any):
        st = copy.deepcopy(ctx.state["sd_state"])
        asks = int(ctx.state.get("sd_asks", 0))
        iid = f"sd_turn_{st['fight']}_{st['turn']}_{asks}"
        reply = ctx.resume_inputs.get(iid)
        if reply is None:
            a, r = active(st["you"]), active(st["rival"])
            yield RequestInput(
                interrupt_id=iid,
                message=(f"Turn {st['turn']}{' of fight ' + str(st['fight']) if ctx.state['sd_fights'] > 1 else ''}: "
                         f"your {a['name']} ({a['cheer']}/{a['max']} Cheer) vs {r['name']} "
                         f"({r['cheer']}/{r['max']} Cheer, {r['house']}). Reply with "
                         f"{_describe_moves(st)}, or forfeit."),
                payload=board(ctx.state, ctx.state.get("sd_last")),
            )
            return
        move = parse_move(reply, st)
        if move is None:
            if asks >= 2:
                move = {"kind": "throw"}
                yield Event(message="I'll throw a snowball for you.")
            else:
                yield Event(state={"sd_asks": asks + 1}, message="That isn't a move. Try throw, ability or switch 2.")
                yield RequestInput(interrupt_id=f"sd_turn_{st['fight']}_{st['turn']}_{asks + 1}",
                                   message=f"Reply with {_describe_moves(st)}.", payload=board(ctx.state))
                return
        if move["kind"] == "forfeit":
            yield Event(message="You threw in the towel.", state={"sd_forfeit": True, "sd_asks": 0})
            yield Event(output=json.dumps({"forfeit": True}), route="forfeit")
            return
        rival = st["rival"]
        voice = (BOSSES[ctx.state["sd_queue"][st["fight"] - 1]]["taunt_style"]
                 if ctx.state["sd_queue"] else "a cheeky, friendly rival from the North Pole forest")
        coach_in = {
            "your_team": [{"slot": i, "name": f["name"], "house": f["house"], "cheer": f["cheer"], "max": f["max"],
                           "throw": f["throw"], "dash": f["dash"],
                           "ability": f"{ABILITIES[f['ability']]['name']}: {ABILITIES[f['ability']]['text']}",
                           "snowed_under": f["ko"]} for i, f in enumerate(rival["team"])],
            "your_active_slot": rival["active"],
            "ability_left": can_use_ability(rival),
            "opponent_active": {k: active(st["you"])[k] for k in ("name", "house", "cheer", "max", "throw", "dash")},
            "your_hit": damage_preview(rival, st["you"]), "their_hit": damage_preview(st["you"], rival),
            "house_rule": "Ember beats Frost, Frost beats Evergreen, Evergreen beats Tinsel, Tinsel beats Ember (x1.5).",
            "legal": legal_moves(rival), "voice": voice,
        }
        yield Event(state={"sd_move": move, "sd_asks": 0})
        yield Event(output=json.dumps(coach_in), route="move")

    coach = make_agent(
        f"{p}_rival_coach", role="copywriter", model_for=model_for, output_schema=RivalMove,
        instruction=(
            "You coach the rival team in Snowball Showdown, a friendly office card game. The user "
            "message is the board from your side. Pick ONE legal move for your active card: "
            "'throw' (a snowball for your_hit damage), 'ability' (only if ability_left; once per "
            "fight) or 'switch' with switch_to = the slot of a bench card that isn't snowed under. "
            "Play to win: finish off a low-Cheer opponent, heal when hurt, switch out of a bad "
            "house matchup. Then write one short playful taunt in the 'voice' given. Office-safe, "
            "never mean about people."
        ),
    )

    @node(name=f"{p}_resolve")
    def resolve(ctx: Context, node_input: Any):
        st = copy.deepcopy(ctx.state["sd_state"])
        taunt = ""
        try:
            call = as_model(node_input, RivalMove)
            kind = call.move.strip().lower()
            rival_move = {"kind": kind, "to": call.switch_to} if kind == "switch" else {"kind": kind}
            if rival_move not in legal_moves(st["rival"]):
                rival_move = rival_fallback(st)
            taunt = call.taunt
        except ValueError:
            rival_move = rival_fallback(st)
        before = set(_ko_list(st))
        log = resolve_turn(st, ctx.state["sd_move"], rival_move, ctx.session.id)
        order = list(ctx.state.get("sd_ko_order", []))
        order += [[st["fight"], w, i] for w, i in _ko_list(st) if (w, i) not in before]
        events = [*ctx.state.get("sd_events", []), *[e["text"] for e in log if e["kind"] in ("ko", "ability")]][-30:]
        winner = fight_winner(st)
        if winner is None and st["turn"] > MAX_TURNS:
            pct = {w: sum(f["cheer"] for f in st[w]["team"]) / sum(f["max"] for f in st[w]["team"])
                   for w in ("you", "rival")}
            winner = "you" if pct["you"] >= pct["rival"] else "rival"
            log.append({"who": winner, "kind": "ko", "text": "Time! The judges score it on Cheer left."})
            for f in st["rival" if winner == "you" else "you"]["team"]:
                f["ko"] = True
        beaten = list(ctx.state.get("sd_beaten", []))
        queue = ctx.state["sd_queue"]
        if winner == "you" and ctx.state["sd_mode"] == "gauntlet":
            beaten.append(queue[st["fight"] - 1])
        state = {"sd_state": st, "sd_ko_order": order, "sd_events": events, "sd_beaten": beaten,
                 "sd_last": log, "sd_taunts": [*ctx.state.get("sd_taunts", []), taunt][-12:]}
        text = " ".join(e["text"] + "." if not e["text"].endswith(("!", ".")) else e["text"] for e in log)
        yield Event(message=(f"💬 {ctx.state['sd_rival_name']}: “{taunt}” " if taunt else "") + text, state=state)
        if winner is None:
            route = "next"
        elif winner == "you" and ctx.state["sd_mode"] == "gauntlet" and len(beaten) < len(queue):
            route = "gift"
        else:
            route = "over"
        yield Event(output=json.dumps({"turn": st["turn"] - 1, "log": [e["text"] for e in log],
                                       "winner": winner}), route=route)

    @node(name=f"{p}_gift", rerun_on_resume=True)
    def gift(ctx: Context, node_input: Any):
        st = copy.deepcopy(ctx.state["sd_state"])
        beaten = ctx.state["sd_beaten"]
        rnd = random.Random(f"gift/{ctx.session.id}/{st['fight']}")
        offer = rnd.sample(sorted(GIFTS), 3)
        iid = f"sd_gift_{st['fight']}"
        reply = ctx.resume_inputs.get(iid)
        nxt = ctx.state["sd_queue"][st["fight"]]
        if reply is None:
            yield RequestInput(
                interrupt_id=iid,
                message=(f"{BOSSES[beaten[-1]]['name']} is snowed under! Before {BOSSES[nxt]['name']}, "
                         "pick a gift: " + "; ".join(f"{i + 1}. {GIFTS[g][0]} ({GIFTS[g][1]})"
                                                    for i, g in enumerate(offer)) + "."),
                payload={"gifts": [{"id": g, "name": GIFTS[g][0], "text": GIFTS[g][1]} for g in offer],
                         "next_boss": {"id": nxt, "name": BOSSES[nxt]["name"], "house": BOSSES[nxt]["house"]},
                         "board": board(ctx.state)},
            )
            return
        text = str(reply.get("result", reply) if isinstance(reply, dict) else reply).strip().lower()
        pick = next((g for i, g in enumerate(offer) if text in (g, str(i + 1), GIFTS[g][0].lower())), offer[0])
        got = apply_gift(st, pick)
        rival_cards = _boss_team(nxt)
        next_fight(st, rival_cards)
        yield Event(message=(f"🎁 {got}! Your team catches its breath (half the missing Cheer back). "
                             f"Fight {st['fight']}: {BOSSES[nxt]['name']} and crew, "
                             f"{BOSSES[nxt]['species']} of {BOSSES[nxt]['house']} House."),
                    state={"sd_state": st, "sd_rival_name": BOSSES[nxt]["name"],
                           "sd_rival_cards": [c.model_dump() for c in rival_cards], "sd_last": []})
        yield Event(output=json.dumps({"gift": pick, "next": nxt}), route="next")

    commentator = make_agent(
        f"{p}_commentator", role="copywriter", model_for=model_for, output_schema=Commentary,
        instruction=(
            "You are Frost, the over-excited sports commentator of Snowball Showdown. The user "
            "message summarises a finished match: both teams, who won, the big moments and the "
            "rival's taunts. Write a punchy two-sentence wrap-up like live TV sports commentary "
            "with a festive pun, naming the star card. Office-safe and kind."
        ),
    )

    @node(name=f"{p}_wrap")
    def wrap(ctx: Context, node_input: Any):
        st = ctx.state["sd_state"]
        won = not ctx.state.get("sd_forfeit") and fight_winner(st) == "you"
        yield Event(output=json.dumps({
            "mode": ctx.state["sd_mode"], "winner": "you" if won else ctx.state["sd_rival_name"],
            "your_team": [f["name"] for f in st["you"]["team"]],
            "rival_team": [f["name"] for f in st["rival"]["team"]],
            "bosses_beaten": [BOSSES[b]["name"] for b in ctx.state.get("sd_beaten", [])],
            "moments": ctx.state.get("sd_events", [])[-10:],
            "taunts": [t for t in ctx.state.get("sd_taunts", []) if t][-3:],
            "forfeit": bool(ctx.state.get("sd_forfeit")),
        }))

    @node(name=f"{p}_finale")
    async def finale(ctx: Context, node_input: Any):
        st = ctx.state["sd_state"]
        try:
            line = as_model(node_input, Commentary).line
        except ValueError:
            line = ""
        won = not ctx.state.get("sd_forfeit") and fight_winner(st) == "you"
        mode, beaten = ctx.state["sd_mode"], ctx.state.get("sd_beaten", [])
        you_cards = [CardRecord.model_validate(c) for c in ctx.state["sd_you_cards"]]
        rival_cards = [CardRecord.model_validate(c) for c in ctx.state["sd_rival_cards"]]
        left = sum(not f["ko"] for f in st["you"]["team"])
        downed = sum(f["ko"] for f in st["rival"]["team"])
        score = f"{downed}-{TEAM - left}"
        kos = [(w, i) for f, w, i in ctx.state.get("sd_ko_order", [])
               if f == st["fight"] and st[w]["team"][i]["ko"]]
        if mode == "gauntlet":
            title = ("NORTH POLE CHAMPION!" if won else f"{len(beaten)} OF {ctx.state['sd_fights']} BOSSES")
        else:
            title = "YOU WIN!" if won else f"{ctx.state['sd_rival_name'].upper()} WINS"
        gif_bytes = showdown_gif([(_png(c), c.name) for c in you_cards],
                                 [(_png(c), c.name) for c in rival_cards], kos,
                                 "you" if won else "rival", title)
        gif = await save_output(ctx, CHALLENGE, "showdown.gif", gif_bytes, "image/gif")
        rewards = binder.record_battle([c.card_id for c in you_cards], won, ctx.state["sd_rival_name"],
                                       mode, beaten if mode == "gauntlet" else [], score)
        bits = [f"+{rewards['xp']} XP each", f"+{rewards['snow']} snowflakes"]
        if rewards["tickets"]:
            bits.append(f"+{rewards['tickets']} pack ticket{'s' * (rewards['tickets'] > 1)}")
        bits += [f"{BOSSES[b]['name']}'s Secret card" for b in rewards["cards"]]
        bits += rewards["level_ups"] + [f"badge: {b}" for b in rewards["badges"]]
        if mode == "gauntlet":
            head = (f"You beat all four bosses: North Pole Champion!" if won
                    else f"The Gauntlet ends at boss {len(beaten) + 1}: you beat {len(beaten)}.")
        elif ctx.state.get("sd_forfeit"):
            head = f"You forfeited to {ctx.state['sd_rival_name']}."
        else:
            head = (f"You win {score}!" if won else f"{ctx.state['sd_rival_name']} wins. Rematch?")
        yield Event(message=f"{head} {line}\nRewards: {', '.join(bits)}.\nReplay saved to "
                            f"{describe_saved(CHALLENGE, ctx.session.id, gif)}",
                    state={"sd_rewards": rewards, "sd_won": won})
        yield Event(output=CreationResult(
            creation_id=ctx.session.id, challenge_id=CHALLENGE, title=head[:80],
            description=(line or head)[:500], artwork=gif, image_operations_used=0,
        ).model_dump())

    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": turn}),
            (turn, {"move": coach, "forfeit": wrap}),
            (coach, resolve),
            (resolve, {"next": turn, "gift": gift, "over": wrap}),  # the loop back is a routed edge
            (gift, {"next": turn}),
            (wrap, commentator, finale),
        ],
    )
