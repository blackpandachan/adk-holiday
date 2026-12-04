"""From the workshop to ADK's own dev UI: the `adk web` command, its URIs on every OS, and the
real hand-off (start adk web, then open a workshop session in it)."""
import nturl2path
import socket
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote, urlparse

import pytest
from fastapi.testclient import TestClient
from google.adk.cli.service_registry import get_service_registry

from holiday_workshop.web.adk_dev_ui import adk_web_command, file_uri, sqlite_url
from tests.fakes import install_services

WIN = PureWindowsPath(r"C:\Users\Kelby Smith\code\adk-holiday\out\.adk_artifacts")


def _adk_artifact_root(uri: str, windows: bool) -> str:
    """ADK 2.15's file:// artifact factory (cli/service_registry.py), with its Windows branch."""
    parsed = urlparse(uri)
    if parsed.netloc not in ("", "localhost"):
        raise ValueError("file:// artifact URIs must reference the local filesystem.")
    path = unquote(parsed.path)
    return nturl2path.url2pathname(path) if windows else path


def test_old_windows_uri_was_rejected_by_adk():
    """What Kelby hit: f"file://{path}" on Windows puts the drive in the host slot."""
    with pytest.raises(ValueError, match="must reference the local filesystem"):
        get_service_registry().create_artifact_service(f"file://{WIN}")


def test_windows_paths_round_trip_through_adk():
    uri = file_uri(WIN)
    assert uri == "file:///C:/Users/Kelby%20Smith/code/adk-holiday/out/.adk_artifacts"
    assert _adk_artifact_root(uri, windows=True) == str(WIN)
    assert sqlite_url(WIN.with_name("adk_sessions.db")) == \
        "sqlite+aiosqlite:///C:/Users/Kelby Smith/code/adk-holiday/out/adk_sessions.db"


def test_posix_uri_is_accepted_by_the_real_adk_factory(tmp_path):
    root = tmp_path / "with space" / ".adk_artifacts"
    service = get_service_registry().create_artifact_service(file_uri(root))
    assert Path(service.root_dir) == root.resolve()
    assert file_uri(PurePosixPath("/home/k/out/.adk_artifacts")) == "file:///home/k/out/.adk_artifacts"


def test_command_names_the_port_and_quotes_uris(monkeypatch):
    monkeypatch.setenv("FESTIVE_ADK_WEB_PORT", "8123")
    cmd = adk_web_command()
    assert cmd.startswith("uv run adk web --port 8123 --session_service_uri \"sqlite+aiosqlite:///")
    assert '--artifact_service_uri "file:///' in cmd and cmd.endswith(" agents")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_workshop_starts_adk_web_and_it_opens_workshop_sessions():
    """The real hand-off: run a workflow in the web app, press Start, and the dev UI on the
    advertised port lists that very session (events and artifacts included)."""
    import httpx

    from tests.fakes import SchemaLlm
    from tests.test_snow_globe import ANSWERS as GLOBE
    from tests.test_web import read_stream

    install_services()
    port = _free_port()
    from holiday_workshop.web.server import create_app
    app = create_app(model_for=lambda role: SchemaLlm(calls=[], answers=GLOBE), persist=True, adk_port=port)
    try:
        with TestClient(app) as c:
            run_id = c.post("/api/runs", data={"workflow": "snow_globe", "form": "{}"}).json()["run_id"]
            assert read_stream(c, run_id)[1] == "done"
            info = c.get("/api/info").json()
            assert info["adk_dev_ui"] == f"http://127.0.0.1:{port}/dev-ui/"
            assert f"--port {port}" in info["adk_web"]
            assert c.get("/api/adk-web").json()["running"] is False

            st = c.post("/api/adk-web/start").json()
            assert st["running"], st
            st = c.get(f"/api/adk-web?app_name=snow_globe&session={run_id}").json()
            assert st["has_session"] is True, st

            api = f"http://127.0.0.1:{port}"
            arts = httpx.get(f"{api}/apps/snow_globe/users/user/sessions/{run_id}/artifacts").json()
            assert arts, "the dev UI sees the run's artifacts"
            assert httpx.get(f"{api}/dev-ui/?app=snow_globe&session={run_id}&userId=user").status_code == 200
    finally:
        app.state.dev_ui.stop()
