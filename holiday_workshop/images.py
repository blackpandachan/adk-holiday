"""Image provider boundary.

Agents never call image models. A deterministic graph node calls an
``ImageProvider`` after the quota ledger has reserved a credit.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import struct
import zlib
from dataclasses import dataclass, field
from typing import Protocol

from google.genai import types

ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024


class ImageProviderError(Exception):
    """Provider call finished without a usable image. ``billed`` says whether it cost money."""

    def __init__(self, msg: str, *, billed: bool = False):
        super().__init__(msg)
        self.billed = billed


class ImagePolicyBlock(ImageProviderError):
    """Provider safety filter blocked the request."""


class AmbiguousImageOutcome(Exception):
    """We don't know whether the call was billed (timeout, dropped connection).

    The ledger must keep the reservation as ``uncertain``; never auto-retry.
    """


@dataclass(frozen=True)
class ImageResult:
    data: bytes
    mime_type: str
    model: str
    provider_request_id: str | None = None
    text: str | None = None


class ImageProvider(Protocol):
    async def generate(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        model: str,
        operation_key: str,
        references: list[types.Part] | None = None,
        reference_labels: list[str] | None = None,
    ) -> ImageResult: ...


def _validate(data: bytes, mime: str) -> None:
    if mime not in ALLOWED_MIME:
        raise ImageProviderError(f"unexpected mime type {mime!r}")
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ImageProviderError("empty or oversized image")


def tiny_png(seed: str, size: int = 8) -> bytes:
    """Deterministic solid-colour PNG, so tests don't need Pillow or a network."""
    r, g, b = hashlib.sha256(seed.encode()).digest()[:3]
    raw = b"".join(b"\x00" + bytes([r, g, b]) * size for _ in range(size))

    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


@dataclass
class FakeImageProvider:
    """Records every dispatch. Used by all CI tests; costs nothing."""

    calls: list[dict] = field(default_factory=list)
    fail_with: Exception | None = None

    async def generate(self, *, prompt, aspect_ratio, model, operation_key, references=None,
                       reference_labels=None):
        self.calls.append(
            dict(prompt=prompt, aspect_ratio=aspect_ratio, model=model,
                 operation_key=operation_key, n_refs=len(references or []),
                 labels=list(reference_labels or []),
                 full_prompt=build_prompt(prompt, references, reference_labels))
        )
        if self.fail_with:
            raise self.fail_with
        return ImageResult(data=tiny_png(operation_key), mime_type="image/png", model=model,
                           provider_request_id=f"fake-{len(self.calls)}")


DEFAULT_REFERENCE_LABEL = ("Approved reference. Keep its exact shape, proportions and "
                           "construction details.")


def build_prompt(prompt: str, references: list | None, labels: list[str] | None = None) -> str:
    """Label each input image by position, as Google's consistent-imagery notebook does
    ("- Image 1: ...", "- Image 2: ..."), so the model knows what each one is and what to keep."""
    if not references:
        return prompt
    labels = list(labels or [])
    labels += [DEFAULT_REFERENCE_LABEL] * (len(references) - len(labels))
    lines = "\n".join(f"- Image {i}: {label}" for i, label in enumerate(labels[: len(references)], 1))
    return f"{lines}\n- Task: {prompt}"


class GeminiImageProvider:
    """Google Gen AI SDK adapter (Gemini Developer API or Vertex, chosen by env).

    SDK-level automatic retries are disabled: a retried image call can bill twice.
    """

    def __init__(self, client=None, timeout_s: float = 120.0):
        from google import genai

        self._client = client or genai.Client(
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
        )
        self._timeout_s = timeout_s

    async def generate(self, *, prompt, aspect_ratio, model, operation_key, references=None,
                       reference_labels=None):
        contents: list = [*(references or []), build_prompt(prompt, references, reference_labels)]
        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            # aspect_ratio None keeps the input image's shape (edits), as Google's notebooks note.
            image_config=types.ImageConfig(aspect_ratio=aspect_ratio, image_size="1K"),
        )
        try:
            resp = await asyncio.wait_for(
                self._client.aio.models.generate_content(model=model, contents=contents, config=config),
                timeout=self._timeout_s,
            )
        except asyncio.TimeoutError as e:
            raise AmbiguousImageOutcome(f"timeout for {operation_key}") from e
        except Exception as e:  # noqa: BLE001 - classify below
            code = getattr(e, "code", None)
            if isinstance(code, int) and 400 <= code < 500 and code != 429:
                raise ImageProviderError(str(e)) from e
            raise AmbiguousImageOutcome(str(e)) from e

        if resp.prompt_feedback and resp.prompt_feedback.block_reason:
            raise ImagePolicyBlock(str(resp.prompt_feedback.block_reason))
        text_bits = []
        for cand in resp.candidates or []:
            for part in (cand.content.parts if cand.content else []) or []:
                if part.inline_data and part.inline_data.data:
                    _validate(part.inline_data.data, part.inline_data.mime_type)
                    return ImageResult(
                        data=part.inline_data.data,
                        mime_type=part.inline_data.mime_type,
                        model=model,
                        provider_request_id=getattr(resp, "response_id", None),
                        text=" ".join(text_bits) or None,
                    )
                if part.text:
                    text_bits.append(part.text)
        finish = resp.candidates[0].finish_reason if resp.candidates else None
        if finish and any(k in str(finish) for k in ("SAFETY", "PROHIBITED", "BLOCK")):
            raise ImagePolicyBlock(str(finish))
        # A completed call that returned no image: treat as billed, report clearly.
        raise ImageProviderError(
            f"no image in response (finish={finish}, text={' '.join(text_bits)[:200]!r})", billed=True
        )
