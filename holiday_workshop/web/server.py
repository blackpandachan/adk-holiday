"""Local workshop web app: `uv run festive-web` then open http://127.0.0.1:8080.

A thin FastAPI layer over the same ADK workflows `adk web` runs. Each run is one ADK
session executed by `Runner.run_async`; its events are turned into a friendly timeline
(and a "Behind the AI" view) and streamed to the page over Server-Sent Events.
Local use only: it binds to 127.0.0.1 and has no authentication.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google.adk.agents.run_config import RunConfig
from google.adk.apps.app import App, ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.artifacts.file_artifact_service import FileArtifactService
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService, InMemorySessionService
from google.adk.utils._function_call_names import REQUEST_INPUT_FUNCTION_CALL_NAME
from google.genai import types

from ..auth import configure_auth
from ..outputs import local_path, output_root
from ..review import catalog, catalog_image
from ..services import get_services
from ..settings import IMAGE_PRICE_USD
from ..workflows.registry import WORKFLOWS, builder, public_registry
from .adk_dev_ui import DevUi, adk_web_command, artifact_dir, dev_ui_url, session_db_path, sqlite_url
from .cards_api import CARD_ROLES, router as cards_router

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
USER = "user"  # the user id `adk web` uses, so its dev UI lists these sessions
DEMOS = STATIC / "demos"


def session_db_url() -> str:
    return sqlite_url(session_db_path())


# Friendly elf names for node roles (matched on the node-name suffix).
ROLES = [
    *CARD_ROLES,
    ("intake", "Workshop desk", "Reads your order and rolls any surprises"),
    ("gift_check", "Santa", "Nice list and gift check (Decisions API)"),
    ("storyteller", "Tinsel", "Storyteller"),
    ("illustrator", "Stitch", "Story illustrator"),
    ("look_director", "Jingle", "Look director"),
    ("stylist", "Jingle", "Edit planner"),
    ("_edit", "Stitch", "Photo editor"),
    ("figure_designer", "Jingle", "Toy designer"),
    ("director", "Jingle", "Creative director"),
    ("designer", "Jingle", "Designer"),
    ("character", "Jingle", "Character designer"),
    ("art_director", "Stitch", "Art director"),
    ("scene_designer", "Stitch", "Set designer"),
    ("portrait", "Stitch", "Image artist"),
    ("make", "Stitch", "Image artist"),
    ("draw", "Stitch", "Comic artist"),
    ("colorway", "Stitch", "Colorway artist"),
    ("stats", "Tinsel", "Statistician"),
    ("lore", "Tinsel", "Storyteller"),
    ("copywriter", "Tinsel", "Copywriter"),
    ("writer", "Tinsel", "Cartoonist"),
    ("poet", "Tinsel", "Plaque poet"),
    ("judge", "Frost", "Head judge"),
    ("check", "Frost", "Quality reviewer"),
    ("pick", "You", "Your decision"),
    ("join", "Join", "Waits for the parallel steps"),
    ("collect", "Bow", "Collects the options"),
    ("assemble", "Bow", "Assembly"),
    ("finish", "Bow", "Assembly"),
    ("poster", "Bow", "Poster layout"),
    ("spin", "Stitch", "360 turntable"),
]


def role_for(node: str) -> tuple[str, str]:
    for key, who, what in ROLES:
        if key in node:
            return who, what
    return "Elf", node


def graph_of(workflow_id: str) -> dict:
    """The workflow's real ADK graph (Workflow.graph), laid out in columns for the web app.

    Columns are the longest path from START with loop-back edges set aside, so a review loop
    (make -> check -> make) shows as one forward step plus a dashed back edge.
    """
    graph = builder(workflow_id)().graph
    names = [n.name for n in graph.nodes]
    out_edges: dict[str, list[str]] = {n: [] for n in names}
    for e in graph.edges:
        out_edges[e.from_node.name].append(e.to_node.name)
    back: set[tuple[str, str]] = set()
    state: dict[str, int] = {}

    def dfs(n: str) -> None:  # 1 = on the stack, 2 = done
        state[n] = 1
        for m in out_edges[n]:
            if state.get(m) == 1:
                back.add((n, m))
            elif m not in state:
                dfs(m)
        state[n] = 2

    dfs(names[0])
    layer = {names[0]: 0}
    for _ in names:  # longest path over the forward edges (graphs are tiny)
        for e in graph.edges:
            a, b = e.from_node.name, e.to_node.name
            if (a, b) not in back and a in layer and layer.get(b, -1) < layer[a] + 1:
                layer[b] = layer[a] + 1
    rows: dict[int, int] = {}
    nodes = []
    for n in names:
        col = layer.get(n, 0)
        who, what = ("Start", "Your order") if n == "__START__" else role_for(n)
        nodes.append({"id": n, "who": who, "what": what, "col": col, "row": rows.get(col, 0),
                      "kind": "start" if n == "__START__" else "join" if who == "Join" else "node"})
        rows[col] = rows.get(col, 0) + 1
    seen: set[tuple[str, str]] = set()
    edges = []
    for e in graph.edges:
        key = (e.from_node.name, e.to_node.name)
        if key in seen:  # several routes between the same pair: one arrow, routes joined
            next(x for x in edges if (x["from"], x["to"]) == key)["route"] += f" / {e.route}"
            continue
        seen.add(key)
        edges.append({"from": key[0], "to": key[1], "route": str(e.route) if e.route else "",
                      "back": key in back})
    return {"workflow": workflow_id, "name": graph.nodes[0].name and workflow_id,
            "nodes": nodes, "edges": edges}


def _short(value: Any, limit: int = 1200) -> Any:
    if isinstance(value, dict) and "decisions" in value:  # probability bars in the web app
        return value
    text = value if isinstance(value, str) else json.dumps(value, default=str, indent=1)
    return text if len(text) <= limit else text[:limit] + " …"


@dataclass
class Run:
    id: str
    workflow: str
    session_id: str
    form: dict = field(default_factory=dict)
    started: float = field(default_factory=time.time)
    events: list[dict] = field(default_factory=list)
    cond: asyncio.Condition = field(default_factory=asyncio.Condition)
    pending: dict | None = None  # {"id", "invocation_id", "message", "payload"}
    status: str = "running"  # running | waiting | done | failed
    last_step_at: float = field(default_factory=time.time)
    seen_paths: set = field(default_factory=set)
    task: asyncio.Task | None = None

    async def push(self, kind: str, **data):
        async with self.cond:
            self.events.append({"seq": len(self.events), "kind": kind,
                                "t": round(time.time() - self.started, 2), **data})
            self.cond.notify_all()

    def file_url(self, filename: str, version: int) -> str:
        """Where the local copy of an artifact lives (served under /out/)."""
        rel = local_path(self.workflow, self.session_id, filename, version).relative_to(output_root())
        return f"/out/{rel.as_posix()}"

    def save(self) -> None:
        """Write run.json beside the outputs: the trace the Runs page and demos replay."""
        folder = output_root() / self.workflow / self.session_id[:8]
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "run.json").write_text(json.dumps({
                "id": self.id, "workflow": self.workflow, "session_id": self.session_id,
                "form": self.form, "started": self.started, "status": self.status,
                "events": self.events}, default=str, indent=1))
        except OSError as e:
            log.warning("could not save run %s: %s", self.id, e)


class Workshop:
    def __init__(self, model_for=None, persist: bool = True):
        self.model_for = model_for  # tests pass a fake model; None uses the configured one
        self.auth = configure_auth()
        self.services = get_services()
        if persist:
            # The same stores `adk web` can open (adk_web_command), so every run can be
            # inspected in ADK's dev UI too: events, state, graph and artifacts.
            output_root().mkdir(parents=True, exist_ok=True)
            self.sessions = DatabaseSessionService(db_url=session_db_url())
            self.artifacts = FileArtifactService(artifact_dir())
        else:
            self.sessions = InMemorySessionService()
            self.artifacts = InMemoryArtifactService()
        self.runners: dict[str, Runner] = {}
        self.runs: dict[str, Run] = {}

    def runner(self, workflow: str) -> Runner:
        if workflow not in self.runners:
            app = App(name=workflow, root_agent=(builder(workflow)(model_for=self.model_for) if self.model_for
                                  else builder(workflow)()),
                      resumability_config=ResumabilityConfig(is_resumable=True))
            self.runners[workflow] = Runner(app=app, session_service=self.sessions,
                                            artifact_service=self.artifacts)
        return self.runners[workflow]

    async def start(self, workflow: str, form: dict,
                    uploads: "list[tuple[bytes, str]] | tuple[bytes, str] | None" = None) -> Run:
        runner = self.runner(workflow)
        session = await self.sessions.create_session(app_name=workflow, user_id=USER)
        run = Run(id=session.id, workflow=workflow, session_id=session.id, form=form)
        self.runs[run.id] = run
        parts = [types.Part(text=json.dumps(form))]
        if isinstance(uploads, tuple):
            uploads = [uploads]
        for data, mime in uploads or []:
            parts.append(types.Part.from_bytes(data=data, mime_type=mime))
        msg = types.Content(role="user", parts=parts)
        run.task = asyncio.create_task(self._drive(run, runner, msg))
        return run

    async def reply(self, run: Run, text: str) -> None:
        if run.status != "waiting" or not run.pending:
            raise HTTPException(409, "This run is not waiting for an answer.")
        pending, run.pending = run.pending, None
        run.status = "running"
        await run.push("you", text=text)
        msg = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
            id=pending["id"], name=REQUEST_INPUT_FUNCTION_CALL_NAME, response={"result": text}))])
        run.task = asyncio.create_task(
            self._drive(run, self.runner(run.workflow), msg, invocation_id=pending["invocation_id"]))

    async def _drive(self, run: Run, runner: Runner, msg, invocation_id: str | None = None):
        rc = RunConfig(max_llm_calls=self.services.settings.max_llm_calls_per_invocation * 2)
        try:
            async for event in runner.run_async(user_id=USER, session_id=run.session_id,
                                                new_message=msg, invocation_id=invocation_id,
                                                run_config=rc):
                await self._translate(run, event)
            if run.status == "running":
                run.status = "done"
                await run.push("done", spend=self.spend(run))
        except Exception as e:  # noqa: BLE001 - show the person something useful
            log.exception("run %s failed", run.id)
            run.status = "failed"
            await run.push("error", text=_friendly_error(e))
        run.save()

    async def _translate(self, run: Run, event) -> None:
        path = event.node_info.path if getattr(event, "node_info", None) else ""
        node = path.split("/")[-1].split("@")[0] if path else ""
        if event.content and event.content.parts:
            for part in event.content.parts:
                fc = part.function_call
                if fc and fc.name == REQUEST_INPUT_FUNCTION_CALL_NAME:
                    args = dict(fc.args or {})
                    run.pending = {"id": fc.id, "invocation_id": event.invocation_id,
                                   "message": args.get("message"), "payload": args.get("payload")}
                    run.status = "waiting"
                    await run.push("ask", node=node, text=args.get("message") or "",
                                   payload=args.get("payload"))
                elif part.text and event.author != "user" and not event.partial:
                    if node and "@" in path and event.output is None and (event.author or "") == run.workflow:
                        await run.push("message", node=node, text=part.text)
        if event.actions and event.actions.artifact_delta:
            for filename, version in event.actions.artifact_delta.items():
                await run.push("artifact", node=node, filename=filename, version=version,
                               url=f"/api/runs/{run.id}/files/{filename}?version={version}",
                               file=run.file_url(filename, version))
        if event.output is not None and node:
            key = (path, json.dumps(event.output, default=str)[:200])
            if key in run.seen_paths:  # a resumed run replays earlier outputs
                return
            run.seen_paths.add(key)
            who, what = role_for(node)
            now = time.time()
            await run.push("step", node=node, who=who, what=what,
                           ms=int((now - run.last_step_at) * 1000), output=_short(event.output))
            run.last_step_at = now
            if isinstance(event.output, dict) and "creation_id" in event.output:
                refs = [event.output["artwork"], *(event.output.get("extra_artifacts") or [])]
                files = {f"{a['filename']}@{a['version']}": run.file_url(a["filename"], a["version"])
                         for a in refs if a}
                await run.push("result", result=event.output, files=files,
                               url=f"/api/runs/{run.id}/files/{event.output['artwork']['filename']}"
                                   f"?version={event.output['artwork']['version']}")

    def spend(self, run: Run) -> dict:
        ops = self.services.ledger.operations(run.session_id)
        images = [o for o in ops if o.status in ("completed", "failed_billable")]
        cost = sum(IMAGE_PRICE_USD.get(o.model, 0.067) for o in images)
        return {"images": len(images), "models": sorted({o.model for o in images}),
                "usd": round(cost, 3), "session_cap": self.services.ledger.budget()}


def _friendly_error(e: Exception) -> str:
    text = str(e)
    low = text.lower()
    if "api key" in low or "permission" in low or "401" in low or "403" in low:
        return "Your credentials were refused. Run `uv run festive-doctor` to check them."
    if "429" in low or "resource exhausted" in low or "quota" in low:
        return "The model is rate-limited right now. Wait a minute and try again."
    if "llmcallslimitexceeded" in type(e).__name__.lower():
        return "This run hit its model-call limit and stopped safely."
    return f"Something went wrong in the workshop: {text[:300]}"


def _summary(data: dict) -> dict:
    result = next((e for e in reversed(data.get("events", [])) if e.get("kind") == "result"), None)
    done = next((e for e in reversed(data.get("events", [])) if e.get("kind") == "done"), None)
    thumb = None
    if result:
        art = result["result"]["artwork"]
        thumb = result.get("files", {}).get(f"{art['filename']}@{art['version']}")
    return {"workflow": data["workflow"], "session_id": data["session_id"],
            "started": data.get("started"), "status": data.get("status"),
            "title": result["result"]["title"] if result else None, "thumb": thumb,
            "steps": sum(1 for e in data.get("events", []) if e.get("kind") == "step"),
            "spend": done["spend"] if done else None}


def list_history(limit: int = 200) -> list[dict]:
    items = []
    for f in output_root().glob("*/*/run.json"):
        try:
            items.append(_summary(json.loads(f.read_text())))
        except (OSError, ValueError, KeyError) as e:
            log.warning("skipping %s: %s", f, e)
    items.sort(key=lambda i: i.get("started") or 0, reverse=True)
    return items[:limit]


def list_demos() -> dict:
    try:
        return json.loads((DEMOS / "index.json").read_text())
    except (OSError, ValueError):
        return {}


def create_app(model_for=None, persist: bool | None = None, adk_port: int | None = None) -> FastAPI:
    app = FastAPI(title="PUMA North Pole Workshop")
    shop = Workshop(model_for, persist=(model_for is None) if persist is None else persist)
    app.state.shop = shop
    dev_ui = app.state.dev_ui = DevUi(adk_port)  # after Workshop: configure_auth loads .env

    @app.get("/api/info")
    async def info():
        s = shop.services.settings
        return {**public_registry(), "auth": shop.auth.detail, "auth_ok": shop.auth.ok,
                "fake_images": type(shop.services.images).__name__ == "FakeImageProvider",
                "budget": shop.services.ledger.budget(), "cap_usd": s.event_budget_usd,
                "output_dir": str(output_root()), "demos": list_demos(),
                "adk_web": adk_web_command(dev_ui.port), "adk_dev_ui": dev_ui_url(dev_ui.port)}

    @app.get("/api/adk-web")
    async def adk_web_status(app_name: str | None = None, session: str | None = None):
        """Is ADK's dev UI up on its port, and does it read this workshop's session store?"""
        return await asyncio.to_thread(dev_ui.status, app_name, session)

    @app.post("/api/adk-web/start")
    async def adk_web_start():
        """Start `adk web` with the workshop's stores (local use only, like the rest of the app)."""
        return await asyncio.to_thread(dev_ui.start)

    @app.get("/api/catalog/{product_id}/image")
    async def catalog_packshot(product_id: str):
        product = catalog().get(product_id)
        path = catalog_image(product) if product else None
        if path is None:
            raise HTTPException(404, "no reference image for that product")
        return FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/api/graph/{workflow_id}")
    async def graph(workflow_id: str):
        try:
            return graph_of(workflow_id)
        except KeyError:
            raise HTTPException(404, "No such workflow") from None

    @app.get("/api/history")
    async def history():
        return {"runs": list_history()}

    @app.get("/api/history/{workflow}/{session}")
    async def history_run(workflow: str, session: str):
        f = (output_root() / workflow / session[:8] / "run.json").resolve()
        if output_root().resolve() not in f.parents or not f.is_file():
            raise HTTPException(404, "No such run")
        return json.loads(f.read_text())

    @app.post("/api/runs")
    async def start(request: Request):
        # Multipart: workflow, form (JSON) and photos. Each photo field is photo_<slot>, e.g.
        # photo_star, photo_place (holiday_workshop/photos.py); a plain "photo" is the first slot.
        fields = await request.form()
        workflow = str(fields.get("workflow") or "")
        wf = next((w for w in WORKFLOWS if w["id"] == workflow), None)
        if wf is None:
            raise HTTPException(404, "Unknown workflow")
        try:
            data = json.loads(str(fields.get("form") or "{}"))
            assert isinstance(data, dict)
        except (ValueError, AssertionError):
            raise HTTPException(400, "form must be a JSON object")
        data = {k: v for k, v in data.items() if v not in ("", None, []) and k != "photos"}
        slots = [s["role"] for s in wf.get("photos") or []]
        uploads: list[tuple[str, bytes, str]] = []
        for key, value in fields.multi_items():
            if not (key == "photo" or key.startswith("photo_")) or not getattr(value, "filename", None):
                continue
            role = key[len("photo_"):] if key.startswith("photo_") else (slots[0] if slots else "")
            if slots and role not in slots:
                raise HTTPException(400, f"Unknown photo slot {role!r}")
            body = await value.read()
            if len(body) > 7 * 1024 * 1024:
                raise HTTPException(413, "Photo is larger than 7 MB")
            if value.content_type not in ("image/png", "image/jpeg", "image/webp"):
                raise HTTPException(415, "Use a PNG, JPEG or WebP photo")
            uploads.append((role, body, value.content_type))
        if len({r for r, _, _ in uploads}) != len(uploads):
            raise HTTPException(400, "One photo per slot")
        if slots and uploads:
            data["photos"] = [r for r, _, _ in uploads]  # tells the workflow which slot is which
        run = await shop.start(workflow, data, [(b, m) for _, b, m in uploads])
        return {"run_id": run.id}

    def get_run(run_id: str) -> Run:
        run = shop.runs.get(run_id)
        if not run:
            raise HTTPException(404, "Unknown run")
        return run

    @app.get("/api/runs/{run_id}/events")
    async def events(run_id: str, after: int = -1):
        run = get_run(run_id)

        async def stream():
            seq = after
            while True:
                async with run.cond:
                    while len(run.events) <= seq + 1 and run.status in ("running",):
                        try:
                            await asyncio.wait_for(run.cond.wait(), timeout=15)
                        except asyncio.TimeoutError:
                            break
                    new = run.events[seq + 1:]
                for ev in new:
                    seq = ev["seq"]
                    yield f"id: {seq}\ndata: {json.dumps(ev, default=str)}\n\n"
                if not new:
                    yield ": keep-alive\n\n"
                if run.status in ("done", "failed", "waiting") and seq >= len(run.events) - 1:
                    yield f"event: status\ndata: {json.dumps({'status': run.status})}\n\n"
                    return

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    @app.post("/api/runs/{run_id}/reply")
    async def reply(run_id: str, body: dict):
        await shop.reply(get_run(run_id), str(body.get("text", ""))[:200])
        return {"ok": True}

    @app.get("/api/runs/{run_id}/files/{filename}")
    async def file(run_id: str, filename: str, version: int | None = None, download: int = 0):
        run = get_run(run_id)
        part = await shop.artifacts.load_artifact(app_name=run.workflow, user_id=USER,
                                                  session_id=run.session_id, filename=filename,
                                                  version=version)
        if part is None or part.inline_data is None:
            raise HTTPException(404, "No such file")
        headers = {"Content-Disposition": f'attachment; filename="{run.workflow}-{filename}"'} if download else {}
        return Response(part.inline_data.data, media_type=part.inline_data.mime_type, headers=headers)

    @app.get("/api/gallery")
    async def gallery():
        root = output_root()
        items = []
        if root.exists():
            for f in root.glob("*/*/*.*"):
                if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif") and not f.name.startswith("your-"):
                    items.append({"workflow": f.parts[-3], "session": f.parts[-2], "name": f.name,
                                  "url": f"/out/{f.relative_to(root).as_posix()}",
                                  "mtime": f.stat().st_mtime,
                                  "final": f.name.startswith(("card", "poster", "spin.", "spin-v", "comic-page",
                                                               "figure-card"))
                                  and not f.name.startswith(("card-holo", "card-reveal"))})
        items.sort(key=lambda i: i["mtime"], reverse=True)
        return {"items": items[:300]}

    @app.get("/out/{path:path}")
    async def out_file(path: str):
        root = output_root().resolve()
        f = (root / path).resolve()
        if root not in f.parents or not f.is_file():
            raise HTTPException(404, "No such file")
        return FileResponse(f)

    app.include_router(cards_router)  # the card game page: binder, card files, bosses
    app.mount("/fonts", StaticFiles(directory=Path(__file__).parents[1] / "fonts"), name="fonts")
    app.mount("/brand", StaticFiles(directory=Path(__file__).parents[1] / "brand"), name="brand")
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app


def main() -> None:
    import argparse
    import webbrowser

    import uvicorn

    ap = argparse.ArgumentParser(description="PUMA North Pole Workshop (local web app)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--adk-port", type=int, default=None,
                    help="port for ADK's dev UI (adk web); default FESTIVE_ADK_WEB_PORT or 8000")
    ap.add_argument("--with-adk-web", action="store_true",
                    help="also start ADK's dev UI on --adk-port, opening the same sessions")
    args = ap.parse_args()
    status = configure_auth()
    print(f"Credentials: {status.detail}")
    url = f"http://127.0.0.1:{args.port}"
    print(f"Workshop open at {url}  (Ctrl+C to stop)")
    app = create_app(adk_port=args.adk_port)
    if args.with_adk_web:
        st = app.state.dev_ui.start()
        print(f"ADK dev UI at {st['url']}" if st["running"]
              else f"ADK dev UI did not start; see {app.state.dev_ui.log_path}")
    else:
        print(f"ADK dev UI (optional): {adk_web_command(app.state.dev_ui.port)}")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        app.state.dev_ui.stop()


if __name__ == "__main__":
    main()
