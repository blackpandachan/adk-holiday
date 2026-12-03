"""Run each in-scope challenge once, end to end, against real Gemini endpoints.

Costs real money (roughly $0.30-0.45 for all five at public rates: up to 10 images
plus ~12 flash-lite text calls). Needs an API key or Vertex ADC (see .env.example).
Images and cards land in out/<challenge>/<session>/.

    uv run python scripts/live_demo.py [challenge ...]

Set FESTIVE_TEST_ALL_LITE=1 to run every challenge on the Lite image model.
The event budget caps spend for this run; the ledger refuses images past it.
"""
from __future__ import annotations

import asyncio
import sys

from google.adk.apps.app import App, ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.utils._function_call_names import REQUEST_INPUT_FUNCTION_CALL_NAME
from google.genai import types

from holiday_workshop.images import GeminiImageProvider
from holiday_workshop.ledger import Ledger
from holiday_workshop.review import GeminiReviewer
from holiday_workshop.services import Services, set_services
from holiday_workshop.settings import get_settings
from holiday_workshop.workflows import holiday_legends, multiverse, snow_globe, sneaker_lab, ugly_sweater

FORMS = {
    "holiday_legends": (holiday_legends, '{"display_name": "Aurora Dash", "archetype": "spreadsheet elf", "department": "Finance", "traits": ["fearless", "cheerful"]}'),
    "ugly_sweater": (ugly_sweater, '{"theme": "new year\'s eve", "absurdity": 5, "department_joke": "endless spreadsheets", "wearer": "corgi"}'),
    "sneaker_lab": (sneaker_lab, '{"product_id": "speedcat", "theme": "christmas", "palette": "candy cane", "scene": "workshop bench", "description": "Santa\'s race-day Speedcats"}'),
    "multiverse": (multiverse, '{"product_id": "rs-x", "universe": "gingerbread", "brief": "hero shot at the cookie castle gates"}'),
    "snow_globe": (snow_globe, '{"product_id": "palermo", "scene": "office", "season": "snow day", "dedication": "For the IT help desk"}'),
}


async def run_one(cid: str) -> None:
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


async def main(ids: list[str]) -> None:
    from holiday_workshop.auth import configure_auth

    status = configure_auth()
    if not status.ok:
        sys.exit(status.detail)
    settings = get_settings()
    cap = settings.event_budget_usd or 0.5
    ledger = Ledger()
    ledger.configure_event(cap)
    set_services(Services(settings=settings, ledger=ledger, images=GeminiImageProvider(),
                          reviewer=GeminiReviewer(model=settings.text_model),
                          default_image_limit=settings.image_credits_per_employee))
    for cid in ids:
        await run_one(cid)
    print("image spend (public list price):", ledger.budget())


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or list(FORMS)))
