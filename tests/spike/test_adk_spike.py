"""SDK spike for google-adk==2.15.1. Each test pins one behaviour the challenges rely on.

Offline tests use function nodes only. Tests marked `live` call Gemini (cheap lite models).
See docs/spike-report.md for the pass/fail summary.
"""
from __future__ import annotations

import asyncio
import collections
import os

import pytest
from google.adk import Agent, Context, Event, Workflow
from google.adk.agents.run_config import RunConfig
from google.adk.apps import App, ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.events import RequestInput
from google.adk.plugins import BasePlugin
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.adk.workflow import JoinNode, NodeTimeoutError, RetryConfig, node
from google.genai import types
from pydantic import BaseModel, ValidationError

from .contracts import ChallengeRequest, ConceptSelection, CreativeBrief
from .harness import APP, USER, interrupts, make_runner, new_session, outputs, resume_message, run, text


async def _run_graph(root, msg='go', **kw):
    r = make_runner(root, **kw)
    await new_session(r)
    return r, await run(r, text(msg))


def _db_runner(path, root, resumable=False):
    ss = DatabaseSessionService(db_url=f'sqlite+aiosqlite:///{path}')
    if resumable:
        app = App(name=APP, root_agent=root, resumability_config=ResumabilityConfig(is_resumable=True))
        return Runner(app=app, session_service=ss)
    return Runner(node=root, app_name=APP, session_service=ss)


# --- Graph shape ------------------------------------------------------------

async def test_route_into_nested_workflow_and_join_shape():
    def validate(node_input: str):
        return ChallengeRequest.model_validate_json(node_input)

    def route(node_input: ChallengeRequest):
        return Event(route=node_input.challenge_id, output=node_input)

    def a(node_input): return 'a'
    def b(node_input): return 'b'
    def sweater(node_input): return 'sweater'
    join = JoinNode(name='legends_join')
    legends = Workflow(name='holiday_legends', edges=[('START', a, join), ('START', b, join)])
    root = Workflow(name='root', edges=[('START', validate, route),
                                        (route, {'ugly_sweater': sweater, 'holiday_legends': legends})])
    req = ChallengeRequest(challenge_id='holiday_legends', theme='t', style='s', description='d')
    r = make_runner(root); await new_session(r)
    ev = await run(r, text(req.model_dump_json()))
    assert outputs(ev)[-1] == ('holiday_legends', {'a': 'a', 'b': 'b'})  # dict keyed by predecessor name
    assert ev[-1].node_info.path == 'root@1/holiday_legends@1/legends_join@1'


async def test_nested_workflow_terminal_output_feeds_next_node():
    def a(node_input): return 'A'
    def after(node_input): return f'got {node_input}'
    inner = Workflow(name='inner', edges=[('START', a)])
    _, ev = await _run_graph(Workflow(name='root', edges=[('START', inner, after)]))
    assert outputs(ev)[-1][1] == 'got A'


def test_duplicate_node_names_rejected_at_construction():
    def a(node_input): return 1
    def a2(node_input): return 2
    a2.__name__ = 'a'
    with pytest.raises(ValidationError, match='Duplicate node names'):
        Workflow(name='dup', edges=[('START', a, a2)])


async def test_unknown_route_ends_run_silently():
    """GOTCHA: no error for an unmatched route. App must validate the enum first."""
    def bad(node_input): return Event(route='nope', output=1)
    def x(node_input): return 'x'
    _, ev = await _run_graph(Workflow(name='r', edges=[('START', bad), (bad, {'yes': x})]))
    assert [o for _, o in outputs(ev)] == [1]
    assert not any(e.error_code for e in ev)


async def test_cycle_with_explicit_cap():
    def refine(ctx: Context, node_input):
        n = ctx.state.get('n', 0) + 1
        ctx.state['n'] = n
        return Event(route='again' if n < 3 else 'done', output=n)
    def finish(node_input): return f'done after {node_input}'
    _, ev = await _run_graph(Workflow(name='c', edges=[('START', refine), (refine, {'again': refine, 'done': finish})]))
    assert [o for _, o in outputs(ev)] == [1, 2, 3, 'done after 3']


async def test_join_failed_branch_raises_out_of_run():
    def ok(node_input): return 'ok'
    def boom(node_input): raise ValueError('branch failed')
    def after(node_input): return node_input
    j = JoinNode(name='j')
    with pytest.raises(ValueError, match='branch failed'):
        await _run_graph(Workflow(name='jf', edges=[('START', ok, j), ('START', boom, j), (j, after)]))


async def test_join_after_exclusive_routes_never_fires():
    """GOTCHA: joining mutually exclusive routes stalls silently (no error, no hang)."""
    def pick(node_input): return Event(route='l', output=1)
    def l(node_input): return 'L'
    def r(node_input): return 'R'
    def after(node_input): return 'joined'
    j = JoinNode(name='j')
    _, ev = await asyncio.wait_for(_run_graph(Workflow(name='je', edges=[
        ('START', pick), (pick, {'l': l, 'r': r}), (l, j), (r, j), (j, after)])), 10)
    assert 'joined' not in [o for _, o in outputs(ev)]


# --- Retry, timeout, cancellation -------------------------------------------

async def test_node_retry():
    calls = {'n': 0}

    @node(retry_config=RetryConfig(max_attempts=3, initial_delay=0.01))
    def flaky(node_input):
        calls['n'] += 1
        if calls['n'] < 3:
            raise ConnectionError('transient')
        return 'ok'
    _, ev = await _run_graph(Workflow(name='rt', edges=[('START', flaky)]))
    assert calls['n'] == 3 and outputs(ev)[-1][1] == 'ok'
    assert [e.error_code for e in ev if e.error_code] == ['ConnectionError', 'ConnectionError']


async def test_node_timeout_raises():
    @node(timeout=0.2)
    async def slow(node_input):
        await asyncio.sleep(2)
    with pytest.raises(NodeTimeoutError):
        await _run_graph(Workflow(name='to', edges=[('START', slow)]))


async def test_abort_signal_stops_run():
    async def slow(node_input):
        await asyncio.sleep(5)
        return 'late'
    def first(node_input): return 'first'
    r = make_runner(Workflow(name='ab', edges=[('START', first, slow)])); await new_session(r)
    sig, got = asyncio.Event(), []

    async def consume():
        async for ev in r.run_async(user_id=USER, session_id='s1', new_message=text('go'), abort_signal=sig):
            got.append(ev.output)
            if ev.output == 'first':
                sig.set()
    await asyncio.wait_for(consume(), 3)
    assert 'late' not in got


# --- Human input and resume -------------------------------------------------

CALLS: collections.Counter = collections.Counter()


def _sweater_graph():
    def make(ctx: Context, node_input):
        CALLS['make'] += 1
        ctx.state['brief'] = {'theme': 'snow'}
        return {'concepts': ['c0', 'c1', 'c2']}

    async def ask(node_input):
        CALLS['ask'] += 1
        yield RequestInput(message='Pick', payload=node_input, response_schema=ConceptSelection)

    def after(ctx: Context, node_input: ConceptSelection):
        CALLS['after'] += 1
        return {'choice': node_input.concept_id, 'brief': ctx.state.get('brief')}
    return Workflow(name='sweater', edges=[('START', make, ask, after)])


@pytest.mark.parametrize('resumable', [False, True])
async def test_request_input_resume_across_restart(tmp_path, resumable):
    CALLS.clear()
    wf, db = _sweater_graph(), tmp_path / 'sessions.db'
    r1 = _db_runner(db, wf, resumable); await new_session(r1)
    ev = await run(r1, text('go'))
    [fc] = interrupts(ev)
    assert set(fc.args) >= {'interruptId', 'payload', 'message', 'response_schema'}
    # New runner + new session service on the same DB simulates a process restart.
    ev2 = await run(_db_runner(db, wf, resumable), resume_message(fc.id, {'concept_id': 'c1', 'cancel': False}))
    assert outputs(ev2)[-1][1] == {'choice': 'c1', 'brief': {'theme': 'snow'}}
    assert dict(CALLS) == {'make': 1, 'ask': 1, 'after': 1}  # upstream nodes not replayed

    # Duplicate resume never re-executes nodes. Non-resumable mode emits nothing;
    # resumable mode replays old events and echoes the new (ignored) reply.
    ev3 = await run(_db_runner(db, wf, resumable), resume_message(fc.id, {'concept_id': 'c2', 'cancel': False}))
    assert dict(CALLS) == {'make': 1, 'ask': 1, 'after': 1}
    assert (outputs(ev3) == []) is (not resumable)


async def test_resume_reply_omitting_defaulted_field_fails_typed_node(tmp_path):
    """GOTCHA: omitted reply fields arrive as None, not the pydantic default."""
    wf, db = _sweater_graph(), tmp_path / 's.db'
    r = _db_runner(db, wf); await new_session(r)
    [fc] = interrupts(await run(r, text('go')))
    with pytest.raises(ValidationError, match='cancel'):
        await run(_db_runner(db, wf), resume_message(fc.id, {'concept_id': 'c1'}))


async def test_resume_reply_rejected_by_response_schema(tmp_path):
    wf, db = _sweater_graph(), tmp_path / 's.db'
    r = _db_runner(db, wf); await new_session(r)
    [fc] = interrupts(await run(r, text('go')))
    with pytest.raises(Exception, match='Validation failed for interrupt'):
        await run(_db_runner(db, wf), resume_message(fc.id, {'cancel': 'notabool'}))


async def test_dynamic_parent_reruns_children_cached(tmp_path):
    calls, run_ids = collections.Counter(), []
    def sport(node_input): calls['sport'] += 1; return {'requires_equipment': True}
    def equip(node_input): calls['equip'] += 1; return 'mitten'
    async def approve(node_input):
        calls['approve'] += 1
        yield RequestInput(message='ok?', payload=node_input, response_schema=dict)

    @node(rerun_on_resume=True)
    async def parent(ctx: Context, node_input):
        calls['parent'] += 1
        run_ids.append(ctx.run_id)
        s = await ctx.run_node(sport, node_input=node_input)
        e = await ctx.run_node(equip, node_input=s) if s['requires_equipment'] else None
        ok = await ctx.run_node(approve, node_input={'s': s, 'e': e})
        return {'e': e, 'ok': ok}
    wf, db = Workflow(name='games', edges=[('START', parent)]), tmp_path / 'g.db'
    r = _db_runner(db, wf); await new_session(r)
    [fc] = interrupts(await run(r, text('go')))
    ev = await run(_db_runner(db, wf), resume_message(fc.id, {'yes': True}))
    assert outputs(ev)[-1][1] == {'e': 'mitten', 'ok': {'yes': True}}
    assert dict(calls) == {'parent': 2, 'sport': 1, 'equip': 1, 'approve': 1}
    assert run_ids[0] == run_ids[1]


# --- Artifacts ---------------------------------------------------------------

async def test_artifact_versions_and_scope():
    p = types.Part.from_bytes(data=b'\x89PNGfake', mime_type='image/png')

    async def save(ctx: Context, node_input):
        v0 = await ctx.save_artifact('sweater.png', p)
        v1 = await ctx.save_artifact('sweater.png', p)
        uv = await ctx.save_artifact('user:avatar.png', p)
        loaded = await ctx.load_artifact('sweater.png', version=v0)
        return {'v': [v0, v1, uv], 'mime': loaded.inline_data.mime_type}

    async def peek(ctx: Context, node_input):
        return sorted(await ctx.list_artifacts())
    svc = InMemoryArtifactService()
    r, ev = await _run_graph(Workflow(name='a', edges=[('START', save)]), artifact_service=svc)
    assert outputs(ev)[-1][1] == {'v': [0, 1, 0], 'mime': 'image/png'}
    r2 = Runner(node=Workflow(name='a', edges=[('START', peek)]), app_name=APP,
                session_service=r.session_service, artifact_service=svc)
    await new_session(r2, sid='s2')
    assert outputs(await run(r2, text('go'), sid='s2'))[-1][1] == ['user:avatar.png']  # session-scoped by default
    await new_session(r2, sid='s3', user='emp-2')
    assert outputs(await run(r2, text('go'), sid='s3', user='emp-2'))[-1][1] == []


# --- Plugins and event stream -----------------------------------------------

async def test_plugin_hooks_for_function_graph_and_event_fields():
    seen = collections.Counter()

    class Spy(BasePlugin):
        async def before_run_callback(self, **kw): seen['before_run'] += 1
        async def after_run_callback(self, **kw): seen['after_run'] += 1
        async def on_event_callback(self, **kw): seen['on_event'] += 1
        async def before_agent_callback(self, **kw): seen['before_agent'] += 1

    def a(node_input): return 1
    def b(node_input): return 2
    _, ev = await _run_graph(Workflow(name='p', edges=[('START', a, b)]), plugins=[Spy(name='spy')])
    # GOTCHA: no node-started signal for function nodes; only output events reach plugins.
    assert dict(seen) == {'before_run': 1, 'on_event': 2, 'after_run': 1}
    e = [x for x in ev if x.output is not None][0]
    assert e.node_info.path == 'p@1/a@1' and e.id and e.timestamp and e.invocation_id


# --- Live (lite models only) -------------------------------------------------

live = pytest.mark.skipif(not os.environ.get('GEMINI_API_KEY'), reason='needs GEMINI_API_KEY')
TEXT_MODEL = 'gemini-3.1-flash-lite'


class _Req(BaseModel):
    theme: str
    style: str


@pytest.mark.live
@live
async def test_live_agent_schema_in_graph():
    director = Agent(name='creative_director', model=TEXT_MODEL, input_schema=_Req, output_schema=CreativeBrief,
                     instruction='You are a holiday creative director. Write a short ugly-sweater brief.')
    def make_req(node_input): return _Req(theme='snowy penguins', style='retro 8-bit')
    def check(node_input): return type(node_input).__name__, CreativeBrief.model_validate(node_input).title
    _, ev = await _run_graph(Workflow(name='sw', edges=[('START', make_req, director, check)]))
    kind, title = outputs(ev)[-1][1]
    assert kind == 'dict' and title  # agent output arrives downstream as a dict


@pytest.mark.live
@live
async def test_live_max_llm_calls_enforced():
    agents = [Agent(name=f'a{i}', model=TEXT_MODEL, instruction='Reply with one word.') for i in range(3)]
    r = make_runner(Workflow(name='lim', edges=[('START', *agents)])); await new_session(r)
    with pytest.raises(Exception, match='llm calls limit'):
        await run(r, text('hi'), run_config=RunConfig(max_llm_calls=2))


@pytest.mark.live
@live
async def test_live_lite_image_generate_then_reference_edit():
    """Sneaker Lab / Multiverse path: generate, then edit with the result as reference (2 lite images)."""
    from holiday_workshop.images import GeminiImageProvider
    from holiday_workshop.settings import NANO_BANANA_2_LITE
    p = GeminiImageProvider()
    first = await p.generate(prompt='Flat illustration of an ugly holiday sweater with 8-bit penguins, navy background, no text',
                             aspect_ratio='1:1', model=NANO_BANANA_2_LITE, operation_key='spike-gen')
    ref = types.Part.from_bytes(data=first.data, mime_type=first.mime_type)
    edit = await p.generate(prompt='Place this exact sweater, unchanged, on a stand in a gingerbread kingdom. No text.',
                            aspect_ratio='4:3', model=NANO_BANANA_2_LITE, operation_key='spike-edit', references=[ref])
    assert first.mime_type.startswith('image/') and edit.mime_type.startswith('image/')  # JPEG in practice, not PNG
