"""Root workflow: deterministic dispatch to every workshop workflow.

Input: JSON with "challenge_id" plus that challenge's form fields. No model call
decides the route; an unknown id is rejected before routing (an unmatched route
would otherwise end the run silently, per the spike report).
"""
from __future__ import annotations

import json
from typing import Any

from google.adk import Event, Workflow
from google.genai import types

from . import (action_figure, card_pack, holiday_comic, holiday_legends, multiverse, nice_list, photo_booth,
               snow_globe, sneaker_lab, snowball_showdown, ugly_sweater)
from .common import ModelFor, default_model_for

BUILDERS = {
    "sneaker_lab": sneaker_lab.build,
    "holiday_legends": holiday_legends.build,
    "multiverse": multiverse.build,
    "ugly_sweater": ugly_sweater.build,
    "snow_globe": snow_globe.build,
    "holiday_comic": holiday_comic.build,
    "action_figure": action_figure.build,
    "card_pack": card_pack.build,
    "snowball_showdown": snowball_showdown.build,
    "photo_booth": photo_booth.build,
    "nice_list": nice_list.build,
}


def build(model_for: ModelFor = default_model_for) -> Workflow:
    def dispatch(node_input: Any):
        if isinstance(node_input, types.Content):
            node_input = "".join(p.text or "" for p in (node_input.parts or []))
        try:
            data = json.loads(node_input) if isinstance(node_input, str) else dict(node_input)
            challenge = data.pop("challenge_id")
        except (ValueError, TypeError, KeyError):
            data, challenge = None, None
        if challenge not in BUILDERS:
            yield Event(
                message=("Start with JSON naming a challenge, e.g. "
                         '{"challenge_id": "ugly_sweater", "theme": "New Year", "absurdity": 5}. '
                         f"Challenges: {', '.join(BUILDERS)}."),
                route="invalid",
            )
            return
        yield Event(output=json.dumps(data), route=challenge)

    challenges = {cid: b(model_for=model_for) for cid, b in BUILDERS.items()}
    return Workflow(name="forever_festive", edges=[("START", dispatch), (dispatch, challenges)])
