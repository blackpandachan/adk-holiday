"""Shared bits for the live suite: image checks and a cheap vision judge."""
from __future__ import annotations

import io
import re

from PIL import Image


def check_image(data: bytes, name: str, min_side: int = 256) -> tuple[int, int]:
    """A real, decodable image of a sensible size (fake placeholders are tiny and flat)."""
    assert data, f"{name}: empty file"
    from tests.live.conftest import DRY

    if DRY:
        return Image.open(io.BytesIO(data)).size
    img = Image.open(io.BytesIO(data))
    img.load()
    w, h = img.size
    assert min(w, h) >= min_side, f"{name}: only {w}x{h}"
    if getattr(img, "is_animated", False):
        assert img.n_frames >= 2, f"{name}: a GIF with one frame"
    else:
        colors = img.convert("RGB").resize((64, 64)).getcolors(64 * 64)
        assert colors is None or len(colors) > 50, f"{name}: looks like a flat placeholder"
    return w, h


def judge(question: str, *images: bytes) -> tuple[bool, str]:
    """Ask the text model (cheap, multimodal) a yes/no question about the images.

    Used to check that a photo we sent actually shows up in the result (the corgi is on the
    card, the office is in the background), which no offline test can see.
    """
    from tests.live.conftest import DRY

    if DRY:
        return True, "dry run: not judged"
    from google import genai
    from google.genai import types

    from holiday_workshop.settings import get_settings

    parts = []
    for i, data in enumerate(images, 1):
        mime = "image/gif" if data[:3] == b"GIF" else "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
        if mime == "image/gif":  # the model wants a still
            buf = io.BytesIO()
            Image.open(io.BytesIO(data)).convert("RGB").save(buf, "JPEG")
            data, mime = buf.getvalue(), "image/jpeg"
        parts += [types.Part(text=f"Image {i}:"), types.Part.from_bytes(data=data, mime_type=mime)]
    parts.append(types.Part(text=f"{question}\nAnswer YES or NO on the first line, then one short reason."))
    client = genai.Client()  # keep a reference: a collected Client closes its connection mid-call
    resp = client.models.generate_content(model=get_settings().text_model, contents=parts)
    text = (resp.text or "").strip()
    return bool(re.match(r"\W*yes", text, re.I)), text
