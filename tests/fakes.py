"""Test doubles: a schema-keyed fake LLM and runner helpers. No network."""
from __future__ import annotations

import json
from typing import Any, AsyncGenerator

from google.adk.apps.app import App, ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.events._interrupts import extract_event_interrupt_ids
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.utils._function_call_names import REQUEST_INPUT_FUNCTION_CALL_NAME
from google.genai import types
from pydantic import BaseModel

from holiday_workshop.images import FakeImageProvider
from holiday_workshop.ledger import Ledger
from holiday_workshop.services import Services, set_services
from holiday_workshop.settings import Settings


class SchemaLlm(BaseLlm):
    """Answers each request with the canned JSON registered for its response schema."""

    model: str = "fake-schema-llm"
    answers: dict[str, Any] = {}
    calls: list[str] = []

    @classmethod
    def supported_models(cls) -> list[str]:
        return ["fake-schema-llm"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        schema = llm_request.config.response_schema if llm_request.config else None
        key = schema.__name__ if isinstance(schema, type) else str(schema)
        self.calls.append(key)
        answer = self.answers[key]
        if callable(answer):
            answer = answer(llm_request)
        text = answer if isinstance(answer, str) else json.dumps(answer)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


def install_services(event_budget_usd: float = 5.0, image_limit: int = 10) -> Services:
    ledger = Ledger()
    ledger.configure_event(event_budget_usd)
    svc = Services(settings=Settings(), ledger=ledger, images=FakeImageProvider(),
                   default_image_limit=image_limit)
    set_services(svc)
    return svc


class Harness:
    """Runs a workflow through a real ADK Runner with in-memory session + artifact services."""

    def __init__(self, workflow, user_id: str = "emp-1"):
        self.app = App(name="holiday_workshop", root_agent=workflow,
                       resumability_config=ResumabilityConfig(is_resumable=True))
        self.sessions = InMemorySessionService()
        self.artifacts = InMemoryArtifactService()
        self.runner = Runner(app=self.app, session_service=self.sessions,
                             artifact_service=self.artifacts)
        self.user_id = user_id
        self.session_id: str | None = None

    async def start(self, text: str) -> list:
        s = await self.sessions.create_session(app_name=self.app.name, user_id=self.user_id)
        self.session_id = s.id
        return await self._run(types.Content(role="user", parts=[types.Part(text=text)]))

    async def resume(self, interrupt_id: str, invocation_id: str, response: dict) -> list:
        part = types.Part(function_response=types.FunctionResponse(
            id=interrupt_id, name=REQUEST_INPUT_FUNCTION_CALL_NAME, response=response))
        return await self._run(types.Content(role="user", parts=[part]), invocation_id=invocation_id)

    async def _run(self, msg, invocation_id: str | None = None) -> list:
        events = []
        async for e in self.runner.run_async(user_id=self.user_id, session_id=self.session_id,
                                             new_message=msg, invocation_id=invocation_id):
            events.append(e)
        return events

    async def artifact(self, filename: str, version: int | None = None):
        return await self.artifacts.load_artifact(app_name=self.app.name, user_id=self.user_id,
                                                  session_id=self.session_id, filename=filename,
                                                  version=version)


def pending_requests(events) -> list[tuple[str, str, dict]]:
    """(interrupt_id, invocation_id, args) for each RequestInput in the events."""
    out = []
    for e in events:
        for fc in e.get_function_calls():
            if fc.name == REQUEST_INPUT_FUNCTION_CALL_NAME:
                out.append((fc.id, e.invocation_id, dict(fc.args or {})))
    return out


def final_output(events) -> Any:
    """The CreationResult emitted in these events, if any.

    A resumed run replays earlier node outputs first, so pick the result by shape.
    """
    outs = [e.output for e in events
            if isinstance(getattr(e, "output", None), dict) and "creation_id" in e.output]
    return outs[-1] if outs else None


def messages(events) -> list[str]:
    return [p.text for e in events if e.content for p in (e.content.parts or []) if p.text]
