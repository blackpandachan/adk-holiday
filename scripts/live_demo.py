"""Run each in-scope challenge once, end to end, against real Gemini endpoints.

Costs real money (roughly $0.15-0.30 for all four at public rates: up to 6 images
plus ~12 flash-lite text calls). Needs GEMINI_API_KEY. Cards land in out/<challenge>/.

    FESTIVE_EVENT_BUDGET_USD=1 uv run python scripts/live_demo.py [challenge ...]

Set FESTIVE_TEST_ALL_LITE=1 to run every challenge on the Lite image model.
The event budget caps spend for this run; the ledger refuses images past it.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from google.adk.apps.app import App, ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.utils._function_call_names import REQUEST_INPUT_FUNCTION_CALL_NAME
from google.genai import types

from forever_festive.images import GeminiImageProvider
from forever_festive.ledger import Ledger
from forever_festive.review import GeminiReviewer
from forever_festive.services import Services, set_services
from forever_festive.settings import get_settings
from forever_festive.workflows import holiday_legends, multiverse, sneaker_lab, ugly_sweater

FORMS = {
    "holiday_legends": (holiday_legends, '{"display_name": "Aurora Dash", "archetype": "Ice Sprinter", "traits": ["fearless", "cheerful"]}'),
    "ugly_sweater": (ugly_sweater, '{"theme": "New Year countdown", "absurdity": 5, "department_joke": "endless spreadsheets"}'),
    "sneaker_lab": (sneaker_lab, '{"product_id": "suede-classic", "theme": "midnight snowfall", "palette": ["midnight blue", "silver"], "materials": ["velvet", "reflective thread"]}'),
    "multiverse": (multiverse, '{"product_id": "rs-x", "universe": "gingerbread", "brief": "hero shot at the cookie castle gates"}'),
}


async def run_one(cid: str, out: Path) -> None:
    module, form = FORMS[cid]
    app = App(name=cid, root_agent=module.build(),
              resumability_config=ResumabilityConfig(is_resumable=True))
    sessions, artifacts = InMemorySessionService(), InMemoryArtifactService()
    runner = Runner(app=app, session_service=sessions, artifact_service=artifacts)
    s = await sessions.create_session(app_name=cid, user_id="demo")
    msg = types.Content(role="user", parts=[types.Part(text=form)])
    rc = RunConfig(max_llm_calls=get_settings().max_llm_calls_per_invocation)
    for _ in range(3):
        pending = None
        async for e in runner.run_async(user_id="demo", session_id=s.id, new_message=msg, run_config=rc):
            for p in (e.content.parts if e.content else []) or []:
                if p.text and e.author == cid:
                    print(f"[{cid}] {p.text[:300]}")
                if p.function_call and p.function_call.name == REQUEST_INPUT_FUNCTION_CALL_NAME:
                    pending = p.function_call
        if not pending:
            break
        fav = (pending.args.get("payload") or {}).get("favourite", "a")
        print(f"[{cid}] auto-picking Frost's favourite: {fav}")
        msg = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
            id=pending.id, name=REQUEST_INPUT_FUNCTION_CALL_NAME,
            response={"concept_id": fav, "cancel": False}))])
    out.mkdir(parents=True, exist_ok=True)
    for name in await artifacts.list_artifact_keys(app_name=cid, user_id="demo", session_id=s.id):
        part = await artifacts.load_artifact(app_name=cid, user_id="demo", session_id=s.id, filename=name)
        (out / name).write_bytes(part.inline_data.data)
        print(f"[{cid}] saved {out / name}")


async def main(ids: list[str]) -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is not set")
    settings = get_settings()
    cap = settings.event_budget_usd or 0.5
    ledger = Ledger()
    ledger.configure_event(cap)
    set_services(Services(settings=settings, ledger=ledger, images=GeminiImageProvider(),
                          reviewer=GeminiReviewer(model=settings.text_model),
                          default_image_limit=settings.image_credits_per_employee))
    for cid in ids:
        await run_one(cid, Path("out") / cid)
    print("image spend (public list price):", ledger.budget())


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or list(FORMS)))
