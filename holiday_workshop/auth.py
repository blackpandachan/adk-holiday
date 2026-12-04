"""Credential detection for local use.

Two ways to run, picked automatically (override with FESTIVE_AUTH=api_key|vertex):

1. Gemini API key: GEMINI_API_KEY (or GOOGLE_API_KEY) in the environment or .env.
2. Vertex AI with Application Default Credentials: `gcloud auth application-default login`
   plus GOOGLE_CLOUD_PROJECT. Location defaults to "global", where the newest image models live.

Both the Google Gen AI SDK and ADK's Gemini model read the same environment variables, so
configuring them once here covers text agents, image calls and the reviewer.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AuthStatus:
    mode: str | None  # "api_key", "vertex" or None
    detail: str

    @property
    def ok(self) -> bool:
        return self.mode is not None


def load_env_file() -> None:
    """Load ./.env (repo root) without overriding variables that are already set."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv ships with google-adk
        return
    load_dotenv(REPO_ROOT / ".env", override=False)


def _truthy(v: str | None) -> bool:
    return (v or "").strip().lower() in ("1", "true", "yes")


def _adc() -> tuple[bool, str | None]:
    """(credentials found, their default project)."""
    try:
        import google.auth

        _, project = google.auth.default()
        return True, project
    except Exception:  # noqa: BLE001 - no ADC configured
        return False, None


def configure_auth() -> AuthStatus:
    """Detect credentials and set the env vars the SDKs read. Safe to call repeatedly."""
    load_env_file()
    wanted = (os.environ.get("FESTIVE_AUTH") or "auto").lower()
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

    if wanted in ("auto", "api_key") and key and not _truthy(os.environ.get("GOOGLE_GENAI_USE_VERTEXAI")):
        # google-genai (and so ADK) reads GEMINI_API_KEY or GOOGLE_API_KEY by itself. Setting the
        # second one too only makes it warn "Both ... are set" on every call.
        return AuthStatus("api_key", "Gemini API key")

    if wanted in ("auto", "vertex"):
        found, adc_project = _adc()
        if found:
            project = os.environ.get("GOOGLE_CLOUD_PROJECT") or adc_project
            if not project:
                return AuthStatus(None, "ADC found but no project: set GOOGLE_CLOUD_PROJECT")
            os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
            os.environ["GOOGLE_CLOUD_PROJECT"] = project
            os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")
            return AuthStatus("vertex", f"Vertex AI, project {project}, location "
                                        f"{os.environ['GOOGLE_CLOUD_LOCATION']}")

    return AuthStatus(None, "No credentials found. Put GEMINI_API_KEY in .env, or run "
                            "`gcloud auth application-default login` and set GOOGLE_CLOUD_PROJECT.")
