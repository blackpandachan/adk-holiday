"""Elf Postcard: a small, heavily commented ADK graph workflow to copy and experiment with.

    START -> intake -> (writer | art_director) -> join -> finish
                 \\-> "invalid" (nothing else runs)

It shows the five things every workflow in holiday_workshop/workflows/ is made of:

1. a pydantic form, parsed from JSON or plain text by `parse_form`
2. a plain-Python function node that validates input and picks a route
3. LLM agents with structured output (`make_agent` + an `output_schema`)
4. a parallel fan-out joined by a `JoinNode`
5. an optional paid image step (`generate_artwork`, which goes through the spend ledger)

Run it with `uv run adk web playground` and type `a postcard for the IT team` (two text calls,
a fraction of a cent). Send `{"to": "Finance", "image": true}` to also draw the picture
(one image, about 3 cents). Tests: tests/test_playground.py runs it with fake models.
"""
from __future__ import annotations

from typing import Any

from google.adk import Context, Event, Workflow
from google.adk.workflow import JoinNode, node
from pydantic import BaseModel, ConfigDict, Field

from holiday_workshop.nodes.paid_image import FriendlyStop, generate_artwork
from holiday_workshop.schemas.contracts import CreativeBrief, LlmOutput
from holiday_workshop.workflows.common import (ModelFor, as_model, default_model_for, make_agent,
                                               parse_form)

WORKFLOW_ID = "elf_postcard"  # also the output folder: out/elf_postcard/<session>/


# 1. The form. Every field has a default, so plain text (which lands in `description`) works too.
class PostcardForm(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown JSON keys are an error, not ignored
    to: str = Field(default="", max_length=60)  # empty: the writer works it out from the idea
    description: str = Field(default="a cosy holiday greeting", max_length=300)
    image: bool = False  # off by default so experimenting costs almost nothing


# 3a. What the writer agent must return. LlmOutput ignores extra keys and clips long strings.
class Greeting(LlmOutput):
    headline: str = Field(max_length=60)
    message: str = Field(max_length=300)


def build(model_for: ModelFor = default_model_for, name: str = WORKFLOW_ID) -> Workflow:
    """Build a fresh graph. Tests pass `model_for` to swap in fake models (tests/fakes.py)."""

    # 2. A function node. It receives the user's message, and each `yield Event(...)` can carry
    #    a message for the chat, state to store, an output for the next node and a route.
    async def intake(ctx: Context, node_input: Any):
        try:
            form = parse_form(node_input, PostcardForm)
        except ValueError as e:
            yield Event(message=f"{e} Nothing was spent.", route="invalid")
            return
        yield Event(message=f"Writing a postcard for {form.to or 'you'}: {form.description}",
                    state={"postcard_form": form.model_dump()})
        yield Event(route="ok", output=form.model_dump_json())  # the agents see this JSON

    # 3b. Two agents. Node names must be unique in a graph, so they are prefixed with `name`.
    writer = make_agent(
        f"{name}_writer", role="copywriter", model_for=model_for, output_schema=Greeting,
        instruction="You are Tinsel, the North Pole's card writer. The user message is JSON with "
                    "'to' (who the card is for; if empty, work it out from the idea) and "
                    "'description' (the idea). Write a short, kind, funny holiday headline and a "
                    "two-sentence message.",
    )
    art_director = make_agent(
        f"{name}_art_director", role="art_director", model_for=model_for,
        output_schema=CreativeBrief,
        instruction="You are Stitch, the art director. From the JSON in the user message, write an "
                    "image brief for the front of a holiday postcard: one clear scene, bold colours, "
                    "no text in the image. aspect_ratio 3:2.",
    )

    # 4. A JoinNode waits for every incoming branch, then passes a dict keyed by node name.
    join = JoinNode(name=f"{name}_join")

    @node(name=f"{name}_finish")
    async def finish(ctx: Context, node_input: dict[str, Any]):
        greeting = as_model(node_input[f"{name}_writer"], Greeting)
        brief = as_model(node_input[f"{name}_art_director"], CreativeBrief)
        text = f"**{greeting.headline}**\n\n{greeting.message}"
        if ctx.state["postcard_form"]["image"]:
            # 5. The only way to spend money on an image: reserve in the ledger, call the model
            #    once, save the result as an ADK artifact and a file under out/.
            try:
                art = await generate_artwork(ctx, brief, slot="postcard", challenge_id=WORKFLOW_ID)
            except FriendlyStop as e:
                yield Event(message=str(e))
                return
            text += f"\n\nThe picture is in the Artifacts tab as {art.filename}."
        else:
            text += f"\n\n(Picture idea, not drawn: {brief.description})"
        yield Event(message=text)
        yield Event(output={"headline": greeting.headline, "message": greeting.message})

    # The graph. A tuple is a chain; a dict maps a route name to the next node(s); a tuple of
    # nodes inside a chain runs them in parallel. A route with no edge simply ends the run.
    return Workflow(
        name=name,
        edges=[
            ("START", intake),
            (intake, {"ok": (writer, art_director)}),
            ((writer, art_director), join, finish),
        ],
    )
