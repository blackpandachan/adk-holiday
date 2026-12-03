"""Side by side: our real text agents on two text models, with tokens, latency and cost.

    uv run python scripts/compare_text_models.py                       # flash-lite vs Gemini 4 Hydrogen
    uv run python scripts/compare_text_models.py gemini-3.1-flash-lite gemini-3.5-flash-lite
    uv run python scripts/compare_text_models.py gemini-3.1-flash-lite gemini-4-hydrogen@low   # thinking level

Each agent gets its real instruction and output schema (built by the workflow itself) and the
exact input it received in the recorded demo run (static/demos/<workflow>/run.json), so the
only difference between columns is the model. Writes docs/text-models/<a>-vs-<b>.md and .json.
Costs a few cents: 8 agents x 2 models, one call each.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from google.adk.apps.app import App  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402

from holiday_workshop.auth import configure_auth  # noqa: E402

DEMOS = ROOT / "holiday_workshop" / "web" / "static" / "demos"
# USD per 1M tokens, Standard tier (ai.google.dev pricing, read 2026-12-02). Thinking bills as output.
PRICES = {"gemini-3.1-flash-lite": (0.25, 1.50), "gemini-3.5-flash-lite": (0.30, 2.50),
          "gemini-4-hydrogen": (1.50, 7.50), "gemini-4-neon": (3.00, 15.00)}

# (workflow, agent node, the step whose recorded output is this agent's input, what it writes)
CASES = [
    ("holiday_comic", "holiday_comic_writer", "intake", "comic script (4 panels, lettered words)"),
    ("holiday_legends", "holiday_legends_stats", "holiday_legends_character_director", "card stats and ability"),
    ("holiday_legends", "holiday_legends_lore", "holiday_legends_character_director", "card lore"),
    ("ugly_sweater", "ugly_sweater_judge", "collect", "judge's critique and scores"),
    ("snow_globe", "snow_globe_plaque_poet", "intake", "rhyming plaque"),
    ("action_figure", "action_figure_box_copywriter", "intake", "toy box copy and slogan"),
    ("sneaker_lab", "sneaker_lab_copywriter", "sneaker_lab_finish", "launch copy"),
    ("nice_list", "nice_list_storyteller", "intake", "Santa's Gift Check story"),
]


def recorded_input(workflow: str, step: str):
    run = json.loads((DEMOS / workflow / "run.json").read_text())
    out = next(e["output"] for e in run["events"] if e["kind"] == "step" and e["node"] == step)
    if isinstance(out, dict) and "letter_brief" in out:
        return out["letter_brief"]
    return out if isinstance(out, str) else json.dumps(out)


def agent_for(workflow: str, node: str, model: str):
    """`model@level` sets the thinking level (e.g. gemini-4-hydrogen@low)."""
    from holiday_workshop.workflows.registry import builder

    name, _, level = model.partition("@")
    graph = builder(workflow)(model_for=lambda role: name).graph
    agent = next(n for n in graph.nodes if n.name == node)
    if level:
        agent.generate_content_config = types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=level))
    return agent


async def run_one(workflow: str, node: str, step: str, model: str) -> dict:
    agent = agent_for(workflow, node, model)
    text = recorded_input(workflow, step)
    if text.endswith(" …"):
        return {"error": "recorded input was truncated"}
    sessions = InMemorySessionService()
    from google.adk import Workflow

    wf = Workflow(name="compare", edges=[("START", agent)])  # agents run as single-turn graph nodes
    runner = Runner(app=App(name="compare", root_agent=wf), session_service=sessions)
    s = await sessions.create_session(app_name="compare", user_id="u")
    t0 = time.time()
    out, usage = None, {"in": 0, "out": 0, "thinking": 0}
    try:
        async for ev in runner.run_async(user_id="u", session_id=s.id,
                                         new_message=types.Content(role="user", parts=[types.Part(text=text)])):
            um = ev.usage_metadata
            if um:
                usage["in"] += um.prompt_token_count or 0
                usage["out"] += um.candidates_token_count or 0
                usage["thinking"] += um.thoughts_token_count or 0
            if ev.output is not None and getattr(ev, "node_info", None) and node in (ev.node_info.path or ""):
                out = ev.output if isinstance(ev.output, str) else json.dumps(ev.output)
            elif out is None and ev.content and ev.content.parts and not ev.partial:
                t = "".join(p.text or "" for p in ev.content.parts if not p.thought)
                if t.strip():
                    out = t
    except Exception as e:  # noqa: BLE001 - record the failure in the report
        return {"error": f"{type(e).__name__}: {str(e)[:300]}", "seconds": round(time.time() - t0, 1)}
    pin, pout = PRICES.get(model.partition("@")[0], (0, 0))
    usd = (usage["in"] * pin + (usage["out"] + usage["thinking"]) * pout) / 1e6
    try:
        out = json.loads(out)
    except (TypeError, ValueError):
        pass
    return {"output": out, "seconds": round(time.time() - t0, 1), **usage, "usd": round(usd, 5)}


async def main(a: str, b: str) -> None:
    status = configure_auth()
    if not status.ok:
        sys.exit(status.detail)
    rows = []
    for wf, node, step, what in CASES:
        print(f"{node} ...", flush=True)
        ra, rb = await asyncio.gather(run_one(wf, node, step, a), run_one(wf, node, step, b))
        rows.append({"workflow": wf, "agent": node, "writes": what, a: ra, b: rb})
    out_dir = ROOT / "docs" / "text-models"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{a}-vs-{b}"
    (out_dir / f"{stem}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    lines = [f"# {a} vs {b} on our text agents", "",
             "Generated by `scripts/compare_text_models.py`: each agent's real instruction and schema, "
             "fed the exact input from its recorded demo run. One call per model.", "",
             f"| Agent | Writes | {a} s | {b} s | {a} tokens (in/out/thinking) | {b} tokens | {a} $ | {b} $ |",
             "|---|---|---|---|---|---|---|---|"]
    tot = {a: 0.0, b: 0.0}
    for r in rows:
        ra, rb = r[a], r[b]
        tok = lambda x: f"{x.get('in', 0)}/{x.get('out', 0)}/{x.get('thinking', 0)}" if "error" not in x else "error"
        lines.append(f"| `{r['agent']}` | {r['writes']} | {ra.get('seconds')} | {rb.get('seconds')} | {tok(ra)} | "
                     f"{tok(rb)} | {ra.get('usd', 0):.4f} | {rb.get('usd', 0):.4f} |")
        tot[a] += ra.get("usd", 0)
        tot[b] += rb.get("usd", 0)
    lines += ["", f"Total: {a} ${tot[a]:.4f}, {b} ${tot[b]:.4f}.", ""]
    for r in rows:
        lines += [f"## `{r['agent']}` ({r['writes']})", ""]
        for m in (a, b):
            res = r[m]
            body = res.get("error") or json.dumps(res.get("output"), indent=1, ensure_ascii=False)
            lines += [f"**{m}**", "", "```json", body, "```", ""]
    (out_dir / f"{stem}.md").write_text("\n".join(lines))
    print(f"wrote docs/text-models/{stem}.md  ({a} ${tot[a]:.4f}, {b} ${tot[b]:.4f})")


if __name__ == "__main__":
    args = sys.argv[1:] or ["gemini-3.1-flash-lite", "gemini-4-hydrogen"]
    asyncio.run(main(*args[:2]))
