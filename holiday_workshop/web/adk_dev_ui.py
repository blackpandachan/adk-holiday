"""Open the web app's runs in ADK's own dev UI (`adk web`), on any OS.

The web app keeps every run in a SQLite session store and a folder of artifacts under the
output folder. `adk web` can open those same stores, so a run made in the workshop shows up
in the dev UI with its events, state, graph and artifacts. Three things have to line up:

* the URIs: `adk web` only accepts ``file:///C:/...`` style artifact URIs. A bare
  ``file://C:\\...`` (what an f-string gives on Windows) parses ``C:`` as a host and fails
  with "file:// artifact URIs must reference the local filesystem".
* the port: the workshop is on 8080, the dev UI on FESTIVE_ADK_WEB_PORT (default 8000),
  and the command we show passes ``--port`` explicitly so the links always match it.
* it has to be running: the web app can probe it and, on request, start it for you.
"""
from __future__ import annotations

import atexit
import logging
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path, PurePath

from ..auth import REPO_ROOT
from ..outputs import output_root

log = logging.getLogger(__name__)

AGENTS_DIR = REPO_ROOT / "agents"
HOST = "127.0.0.1"


def adk_web_port() -> int:
    try:
        return int(os.environ.get("FESTIVE_ADK_WEB_PORT") or 8000)
    except ValueError:
        return 8000


def dev_ui_url(port: int | None = None) -> str:
    return f"http://{HOST}:{port or adk_web_port()}/dev-ui/"


def _absolute(path: PurePath) -> PurePath:
    return Path(path).resolve() if isinstance(path, Path) else path


def file_uri(path: PurePath) -> str:
    """``file:///home/me/out/.adk_artifacts`` or ``file:///C:/Users/me/out/.adk_artifacts``."""
    return _absolute(path).as_uri()


def sqlite_url(path: PurePath) -> str:
    """SQLAlchemy URL with forward slashes, which SQLite accepts on Windows too."""
    return f"sqlite+aiosqlite:///{_absolute(path).as_posix()}"


def session_db_path() -> Path:
    return output_root() / "adk_sessions.db"


def artifact_dir() -> Path:
    return output_root() / ".adk_artifacts"


def adk_web_args(port: int | None = None, *, sessions: PurePath | None = None,
                 artifacts: PurePath | None = None, agents: str = "agents") -> list[str]:
    """Arguments after ``adk``. Run from the repo folder (``agents`` is relative to it)."""
    return ["web", "--port", str(port or adk_web_port()),
            "--session_service_uri", sqlite_url(sessions or session_db_path()),
            "--artifact_service_uri", file_uri(artifacts or artifact_dir()), agents]


def adk_web_command(port: int | None = None, **kw) -> str:
    """The one-liner shown in the web app. Double quotes work in PowerShell, cmd and bash."""
    args = adk_web_args(port, **kw)
    return "uv run adk " + " ".join(f'"{a}"' if "://" in a else a for a in args)


def _get(url: str, timeout: float = 1.5) -> int | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, TimeoutError):
        return None


class DevUi:
    """Probe, and optionally start, an `adk web` that opens the workshop's stores."""

    def __init__(self, port: int | None = None):
        self.port = port or adk_web_port()
        self.proc: subprocess.Popen | None = None
        self.log_path = output_root() / "adk_web.log"

    @property
    def api(self) -> str:
        return f"http://{HOST}:{self.port}"

    def running(self) -> bool:
        return _get(f"{self.api}/list-apps") == 200

    def has_session(self, app: str, session: str) -> bool:
        """True when the dev UI on this port reads our session store (not adk web's default)."""
        return _get(f"{self.api}/apps/{app}/users/user/sessions/{session}", timeout=5) == 200

    def status(self, app: str | None = None, session: str | None = None) -> dict:
        up = self.running()
        out = {"running": up, "port": self.port, "url": dev_ui_url(self.port),
               "command": adk_web_command(self.port),
               "started_here": bool(self.proc and self.proc.poll() is None)}
        if up and app and session:
            out["has_session"] = self.has_session(app, session)
        if self.proc and self.proc.poll() is not None:
            out["exit_code"] = self.proc.returncode
            out["log_tail"] = self.log_tail()
        return out

    def log_tail(self, n: int = 1500) -> str:
        try:
            return self.log_path.read_text(errors="replace")[-n:]
        except OSError:
            return ""

    def start(self, wait_s: float = 45) -> dict:
        """Start `adk web` with the workshop's stores, as a child of the web app."""
        if self.running():
            return self.status()
        output_root().mkdir(parents=True, exist_ok=True)
        artifact_dir().mkdir(parents=True, exist_ok=True)
        args = adk_web_args(self.port, agents=str(AGENTS_DIR))
        args.insert(1, "--no-reload")
        with open(self.log_path, "w", encoding="utf-8") as log_file:  # the child keeps its own handle
            self.proc = subprocess.Popen([sys.executable, "-m", "google.adk.cli", *args], cwd=REPO_ROOT,
                                         stdout=log_file, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        atexit.register(self.stop)
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline and self.proc.poll() is None:
            if self.running():
                break
            time.sleep(0.5)
        return self.status()

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()

