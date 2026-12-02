"""Save results as ADK artifacts AND as plain files people can open.

Files land in FESTIVE_OUTPUT_DIR (default ./out) as
    out/<challenge>/<session id prefix>/<name>-v<version>.<ext>
A failed file write never fails the run; the ADK artifact is still there.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from google.adk import Context
from google.genai import types

from .auth import REPO_ROOT
from .schemas.contracts import ArtifactReference

log = logging.getLogger(__name__)


def output_root() -> Path:
    return Path(os.environ.get("FESTIVE_OUTPUT_DIR") or REPO_ROOT / "out")


def local_path(challenge: str, session_id: str, filename: str, version: int) -> Path:
    stem, _, ext = filename.rpartition(".")
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", stem or filename)
    return output_root() / challenge / session_id[:8] / f"{safe}-v{version}.{ext or 'bin'}"


async def save_output(ctx: Context, challenge: str, filename: str, data: bytes, mime_type: str,
                      custom_metadata: dict | None = None) -> ArtifactReference:
    part = types.Part.from_bytes(data=data, mime_type=mime_type)
    version = await ctx.save_artifact(filename, part, custom_metadata=custom_metadata)
    if os.environ.get("FESTIVE_SAVE_LOCAL", "1") != "0":
        path = local_path(challenge, ctx.session.id, filename, version)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        except OSError as e:
            log.warning("could not write %s: %s", path, e)
    return ArtifactReference(filename=filename, version=version, mime_type=mime_type)


def describe_saved(challenge: str, session_id: str, ref: ArtifactReference) -> str:
    path = local_path(challenge, session_id, ref.filename, ref.version)
    try:  # short and relative when it is under the folder you started from
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


async def save_motion(ctx: Context, challenge: str, filename: str, make) -> list[ArtifactReference]:
    """Save a locally drawn GIF extra. Best effort: a failure never fails the run."""
    try:
        data = make()
    except Exception as e:  # noqa: BLE001 - an extra must not break the creation
        log.warning("could not draw %s: %s", filename, e)
        return []
    return [await save_output(ctx, challenge, filename, data, "image/gif")]
