"""Gemini Decisions API: typed judgments with calibrated probabilities, no generated text.

https://aistudio.google.com/docs/decisions-api (read 2026-12-02). One request carries a shared
input (text and images) and a map of questions. Each question is one of:

- ``noul``: yes / no. The answer is P(yes), between 0.01 and 0.99.
- ``choice``: pick one option key. Every option gets a probability; they sum to 1.
- ``score``: an ordered scale. The score is the probability-weighted mean level (0-based).

The model (``gemini-decision-1``) writes no output tokens, so a request costs only its input
tokens ($0.10 per 1M on the paid tier, free on the free tier): a whole tribunal with a photo is
a few hundredths of a cent. It is on the Gemini Developer API only (v1beta, API key).

google-genai 3.2 adds ``client.decisions.create``; this repo pins 2.34 for ADK, so we call the
REST endpoint with httpx (already a dependency of ADK). Three deciders share one interface:

- ``GeminiDecider``: the real API (needs GEMINI_API_KEY).
- ``EmulatedDecider``: Vertex AI has no Decisions API, so with ADC we ask the text model for the
  same probabilities as JSON. Not calibrated; the result says so.
- ``FakeDecider``: deterministic, free, for tests and FESTIVE_FAKE_IMAGES=1.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger(__name__)

DECISION_MODEL = "gemini-decision-1"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"
PRICE_PER_M_INPUT = 0.10  # USD per 1M input tokens, paid tier; output is always 0 tokens


class DecisionError(Exception):
    """A user-safe message: the request was refused (safety) or the service failed."""


# ---------- questions ----------

def yes_no(instructions: str, true: str = "", false: str = "") -> dict:
    q: dict[str, Any] = {"type": "noul", "instructions": instructions}
    if true or false:
        q["criteria"] = {"true_description": true, "false_description": false}
    return q


def choice(instructions: str, options: dict[str, str]) -> dict:
    return {"type": "choice", "instructions": instructions, "criteria": options}


def score(instructions: str, levels: list[str]) -> dict:
    return {"type": "score", "instructions": instructions, "criteria": levels}


# ---------- answers ----------

@dataclass
class Answer:
    """One typed answer, normalised so callers never care which decider produced it."""
    type: str  # noul | choice | score
    confidence: float
    noul: float | None = None  # P(yes)
    choice: str | None = None
    score: float | None = None
    probabilities: dict[str, float] = field(default_factory=dict)
    legend: dict[str, str] = field(default_factory=dict)  # score level index -> description

    @property
    def yes(self) -> bool:
        return (self.noul or 0.0) >= 0.5

    @property
    def level(self) -> str:
        """The most likely score level's description."""
        if not self.probabilities:
            return ""
        top = max(self.probabilities, key=self.probabilities.get)
        return self.legend.get(top, top)

    def public(self, top: int = 4) -> dict:
        """Compact form for traces and the web app's probability bars."""
        probs = sorted(self.probabilities.items(), key=lambda kv: -kv[1])[:top]
        out: dict[str, Any] = {"type": self.type, "confidence": round(self.confidence, 3)}
        if self.type == "noul":
            out["p_yes"] = round(self.noul or 0, 3)
        elif self.type == "choice":
            out["choice"] = self.choice
            out["probabilities"] = {k: round(v, 3) for k, v in probs}
        else:
            out["score"] = round(self.score or 0, 2)
            out["level"] = self.level
            out["probabilities"] = {self.legend.get(k, k): round(v, 3) for k, v in probs}
        return out


@dataclass
class Decision:
    answers: dict[str, Answer]
    input_tokens: int = 0
    source: str = DECISION_MODEL  # what produced it, shown in the trace

    @property
    def usd(self) -> float:
        return self.input_tokens * PRICE_PER_M_INPUT / 1_000_000

    def __getitem__(self, key: str) -> Answer:
        return self.answers[key]

    def public(self) -> dict:
        return {"model": self.source, "input_tokens": self.input_tokens,
                "usd": round(self.usd, 6), "answers": {k: a.public() for k, a in self.answers.items()}}


def parse_answer(raw: dict, question: dict) -> Answer:
    t = raw.get("type") or question["type"]
    conf = float(raw.get("confidence") or 0.0)
    if t == "noul":
        p = float(raw.get("noul", 0.5))
        return Answer("noul", conf or max(p, 1 - p), noul=p,
                      probabilities={"yes": p, "no": 1 - p})
    if t == "choice":
        probs = {k: float(v) for k, v in (raw.get("probabilities") or {}).items()}
        pick = raw.get("choice") or (max(probs, key=probs.get) if probs else None)
        return Answer("choice", conf or probs.get(pick, 0.0), choice=pick, probabilities=probs)
    probs = {str(k): float(v) for k, v in (raw.get("probabilities") or {}).items()}
    legend = {str(k): v for k, v in (raw.get("legend") or {}).items()} or \
        {str(i): d for i, d in enumerate(question.get("criteria") or [])}
    val = raw.get("score")
    if val is None:
        val = sum(int(k) * v for k, v in probs.items())
    return Answer("score", conf or (max(probs.values()) if probs else 0.0), score=float(val),
                  probabilities=probs, legend=legend)


# ---------- input ----------

@dataclass
class Image:
    data: bytes
    mime_type: str


def input_blocks(text: str, images: list[Image] | None = None) -> list[dict]:
    """Content blocks in the Interactions API schema. Adjacent text blocks are concatenated with
    no separator, so text ends with a newline."""
    blocks: list[dict] = [{"type": "text", "text": text.rstrip() + "\n"}]
    for img in images or []:
        blocks.append({"type": "image", "mime_type": img.mime_type,
                       "data": base64.b64encode(img.data).decode()})
    return blocks


# ---------- deciders ----------

class Decider(Protocol):
    async def decide(self, *, text: str, questions: dict[str, dict],
                     images: list[Image] | None = None) -> Decision: ...


@dataclass
class GeminiDecider:
    api_key: str | None = None
    timeout_s: float = 60.0
    calls: int = 0

    async def decide(self, *, text, questions, images=None) -> Decision:
        import httpx

        key = self.api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        body = {"model": DECISION_MODEL, "input": input_blocks(text, images), "questions": questions}
        self.calls += 1
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                r = await client.post(ENDPOINT, json=body, headers={"x-goog-api-key": key or ""})
        except httpx.HTTPError as e:
            raise DecisionError("Santa's decision desk did not answer in time. Try again.") from e
        if r.status_code != 200:
            try:
                err = r.json().get("error", {})
            except ValueError:
                err = {}
            code = str(err.get("code") or r.status_code)
            log.warning("decisions API %s: %s", r.status_code, str(err.get("message"))[:300])
            if code in ("safety", "prohibited_content", "blocklist", "image_safety", "content_blocked"):
                raise DecisionError("The decision desk declined to judge this (safety filter). "
                                    "Try a different confession or photo.")
            if r.status_code in (401, 403):
                raise DecisionError("Your API key was refused by the Decisions API.")
            raise DecisionError(f"The Decisions API failed ({r.status_code}). Try again in a moment.")
        data = r.json()
        answers = {k: parse_answer(v, questions[k]) for k, v in data.get("answers", {}).items()}
        tokens = int((data.get("usage") or {}).get("total_input_tokens") or 0)
        return Decision(answers=answers, input_tokens=tokens)


@dataclass
class EmulatedDecider:
    """Vertex AI fallback: the text model returns probabilities as JSON. Not calibrated."""
    model: str
    calls: int = 0

    async def decide(self, *, text, questions, images=None) -> Decision:
        from google import genai
        from google.genai import types

        spec = {}
        for k, q in questions.items():
            if q["type"] == "noul":
                spec[k] = {"question": q["instructions"], "answer": "probability of yes, 0.01-0.99"}
            elif q["type"] == "choice":
                spec[k] = {"question": q["instructions"], "options": q["criteria"],
                           "answer": "a probability for every option key, summing to 1"}
            else:
                spec[k] = {"question": q["instructions"],
                           "levels": {str(i): d for i, d in enumerate(q["criteria"])},
                           "answer": "a probability for every level index, summing to 1"}
        prompt = (
            "Judge the INPUT. For each question key return probabilities as JSON: "
            '{"<key>": {"yes": p} | {"probabilities": {"<option or level>": p}}}. '
            "No other text.\nQUESTIONS: " + json.dumps(spec) + "\nINPUT:\n" + text)
        parts = [types.Part(text=prompt)] + [types.Part.from_bytes(data=i.data, mime_type=i.mime_type)
                                             for i in images or []]
        self.calls += 1
        try:
            resp = await genai.Client().aio.models.generate_content(
                model=self.model, contents=[types.Content(role="user", parts=parts)],
                config=types.GenerateContentConfig(response_mime_type="application/json"))
            data = json.loads(resp.text or "{}")
        except Exception as e:  # noqa: BLE001 - show a friendly message
            raise DecisionError("The judging model failed. Try again in a moment.") from e
        answers = {}
        for k, q in questions.items():
            got = data.get(k) or {}
            if q["type"] == "noul":
                p = min(0.99, max(0.01, float(got.get("yes", 0.5))))
                answers[k] = parse_answer({"type": "noul", "noul": p}, q)
            else:
                keys = list(q["criteria"]) if q["type"] == "choice" else [str(i) for i in range(len(q["criteria"]))]
                raw = {str(o): max(0.0, float((got.get("probabilities") or {}).get(o, 0))) for o in keys}
                total = sum(raw.values()) or 1.0
                probs = {o: v / total for o, v in raw.items()} if sum(raw.values()) else {o: 1 / len(keys) for o in keys}
                answers[k] = parse_answer({"type": q["type"], "probabilities": probs}, q)
        usage = getattr(resp, "usage_metadata", None)
        return Decision(answers=answers, input_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
                        source=f"{self.model} (emulated: Vertex AI has no Decisions API)")


@dataclass
class FakeDecider:
    """Deterministic and free. ``overrides`` pins answers by key: a float for noul, an option key
    for choice, a level index for score. ``calls`` records each request for tests."""
    overrides: dict[str, Any] = field(default_factory=dict)
    calls: list[dict] = field(default_factory=list)

    async def decide(self, *, text, questions, images=None) -> Decision:
        self.calls.append({"text": text, "questions": questions, "images": len(images or [])})
        answers = {}
        for k, q in questions.items():
            h = int(hashlib.sha256(f"{k}:{text}".encode()).hexdigest(), 16)
            want = self.overrides.get(k)
            if q["type"] == "noul":
                p = float(want) if want is not None else 0.2 + (h % 70) / 100
                answers[k] = parse_answer({"type": "noul", "noul": p}, q)
                continue
            keys = list(q["criteria"]) if q["type"] == "choice" else [str(i) for i in range(len(q["criteria"]))]
            top = str(want) if want is not None else keys[h % len(keys)]
            rest = (1 - 0.7) / max(1, len(keys) - 1)
            probs = {o: (0.7 if o == top else rest) for o in keys}
            answers[k] = parse_answer({"type": q["type"], "probabilities": probs}, q)
        return Decision(answers=answers, input_tokens=120 + len(text) // 4, source="fake decider")


def default_decider(auth_mode: str | None, text_model: str, live: bool) -> Decider:
    if not live:
        return FakeDecider()
    if auth_mode == "api_key":
        return GeminiDecider()
    return EmulatedDecider(model=text_model)
