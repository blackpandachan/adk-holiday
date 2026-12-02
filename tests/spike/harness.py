"""Small helpers shared by the spike tests (ADK 2.15.1)."""
from __future__ import annotations
from typing import Any
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.artifacts import InMemoryArtifactService
from google.genai import types

APP = 'ff_spike'
USER = 'emp-1'


def make_runner(root, *, session_service=None, artifact_service=None, plugins=None):
    return Runner(node=root, app_name=APP,
                  session_service=session_service or InMemorySessionService(),
                  artifact_service=artifact_service or InMemoryArtifactService(),
                  plugins=plugins)


async def new_session(runner, sid='s1', user=USER):
    return await runner.session_service.create_session(app_name=APP, user_id=user, session_id=sid)


def text(msg: str) -> types.Content:
    return types.Content(role='user', parts=[types.Part(text=msg)])


def resume_message(interrupt_id: str, response: dict[str, Any]) -> types.Content:
    """Documented-by-source resume format: user FunctionResponse keyed by interrupt id."""
    return types.Content(role='user', parts=[types.Part(function_response=types.FunctionResponse(
        id=interrupt_id, name='adk_request_input', response=response))])


async def run(runner, message, sid='s1', user=USER, **kw):
    events = []
    async for ev in runner.run_async(user_id=user, session_id=sid, new_message=message, **kw):
        events.append(ev)
    return events


def outputs(events):
    return [(e.author, e.output) for e in events if e.output is not None]


def interrupts(events):
    out = []
    for e in events:
        for fc in e.get_function_calls():
            if fc.name == 'adk_request_input':
                out.append(fc)
    return out
