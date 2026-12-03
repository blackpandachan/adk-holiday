# ADK SDK spike report

Date: 2026-12-02. Pinned: `google-adk[db]==2.15.1`, `google-genai==2.34.0`, Python 3.13.
Scope: the patterns challenges 01 to 04 need (Sneaker Lab, Legends, Multiverse, Ugly Sweater).
Evidence: `tests/spike/test_adk_spike.py` (17 offline tests, 3 live tests, all passing).
Run offline: `uv run pytest tests/spike`. Live (about $0.07): `uv run pytest tests/spike -m live`.

Total live spend for the spike: 4 lite images, 1 Nano Banana 2.1 image, plus a handful of flash-lite text calls, under $0.20 at public rates.

## Results against the checklist

The checklist came from the original planning notes ("Forever Festive", see
[developer-guide.md](developer-guide.md#where-the-name-forever-festive-came-from)); they are not part of this repo.

| Checklist item | Result | Notes |
|---|---|---|
| Pin ADK 2.x and lock | PASS | 2.15.1 is the latest 2.x on PyPI. `DatabaseSessionService` needs the `[db]` extra plus `aiosqlite`; added to pyproject. |
| Root/nested graph terminal output, unique names | PASS | A nested `Workflow`'s last output feeds the next node. Duplicate node names fail at construction. |
| Agent schema in single-turn graph | PASS (live) | `input_schema`/`output_schema` work on `gemini-3.1-flash-lite`. Downstream nodes receive a **dict**, not the model; type-hint the parameter to get the model back. |
| Event route/output and cycles | PASS with gotcha | Routing and capped cycles work. **An unmatched route ends the run silently, no error.** Validate the challenge id before routing. |
| JoinNode shape, branch failure | PASS with gotcha | Output is a dict keyed by predecessor node name. A failing branch raises out of `run_async`. **Joining mutually exclusive routes never fires and stalls silently.** |
| RequestInput payload, schema, resume format | PASS with gotcha | Pause emits an `adk_request_input` function call (`interruptId`, `payload`, `message`, `response_schema`). Resume = user message with a `FunctionResponse(id=interrupt_id, name='adk_request_input', response={...})`. Bad types are rejected (`WorkflowDataError`). **Fields omitted from the reply arrive as `None`, not the pydantic default**, so a downstream `ConceptSelection` node fails if the client omits `cancel`. Send the full object or make fields nullable. Earlier brief survives in session state. |
| Persistent pause/resume across restart | PASS | New runner + new `DatabaseSessionService` on the same sqlite file resumes; upstream nodes are not replayed. Works with and without `ResumabilityConfig`; `invocation_id` was not required in either mode. |
| Duplicate resume | PASS with caveat | Never re-executes nodes. Without resumability it emits nothing. With resumability it **replays old events and echoes the ignored reply**, which a UI could misread. Keep the app-side "consume once" check. |
| Dynamic parent re-entry, stable IDs | PASS | `@node(rerun_on_resume=True)` parent reruns on resume; children run via `ctx.run_node` are cached (not re-executed); `ctx.run_id` is stable. |
| Context artifact signatures, versions, scope | PASS | `save_artifact(filename, artifact, custom_metadata=None) -> int` (versions 0, 1, ...). `load_artifact(filename, version=None)`, `list_artifacts()`. Session-scoped by default; `user:` prefix is user-scoped. |
| Node retry / timeout | PASS | `RetryConfig(max_attempts, initial_delay, max_delay, backoff_factor, jitter, exceptions)`; each failed attempt emits an error event. `@node(timeout=...)` raises `NodeTimeoutError` out of the run. |
| Model-call limit | PASS (live) | `RunConfig(max_llm_calls=2)` raises `LlmCallsLimitExceededError` on the third call. Not tested: whether the count resets on resume (assume it does; keep the app ledger). Direct image SDK calls are not counted. |
| App/Runner, event fields | PASS | `Runner(node=workflow, app_name=..., session_service=...)` or `Runner(app=App(root_agent=workflow))`. Events carry `id`, `invocation_id`, `timestamp`, `author`, `output`, `node_info.path` (e.g. `root@1/holiday_legends@1/legends_join@1`). The `plugins=` Runner arg is deprecated; pass plugins via `App`. |
| Plugin hooks / node start events | PASS with gotcha | For function-node graphs only `before_run`, `on_event` (output events) and `after_run` fire. **No native node-started event**, so the progress UI needs a node wrapper. |
| Cancellation | PASS | `run_async(abort_signal=asyncio.Event())` stops the run before the next node. |
| Image generate (lite) | PASS (live) | `gemini-3.1-flash-lite-image` via `GeminiImageProvider`: about 3 s, returns **JPEG (~0.9 MB), not PNG**. |
| Reference image edit (Sneaker Lab, Multiverse) | PASS (live) | One reference image + prompt kept the sweater faithful. **The model added a text caption despite "no text"**, so the reviewer must check for text. |
| Reference edit on `gemini-nano-banana-2.1` | PASS (live, one call via script) | Model id works on the Developer API with the same adapter. About 13 s (vs 4 s lite), JPEG, sweater kept faithful and **no stray text**. Recommended for Sneaker Lab and Multiverse. |
| Multimodal review | PASS (live) | Image bytes as a `Part` to `gemini-3.1-flash-lite` with `response_schema=ProductReview` returned a typed review in 2 s. It scored the captioned image a clean pass, so treat scores as heuristic. |
| API server / SSE, evaluation of graph nodes, telemetry | NOT RUN | Out of scope for the four challenges' core; do with the UI work. |
| Multimodal user photo input (Legends) | NOT RUN | Photo upload is off until privacy approval (D09). |

## What each of the four challenges can rely on

- **01 Sneaker Lab**: reference conditioning works on lite; maker-checker loop = capped cycle + typed review. Add a "contains text" check to the review.
- **02 Legends**: parallel branches + `JoinNode` dict + artifact save; no photo input yet.
- **03 Multiverse**: route on a validated enum (unmatched routes fail silently); reference edit works on lite.
- **04 Ugly Sweater**: parallel concepts + `RequestInput` selection; client must send the full `ConceptSelection`.
