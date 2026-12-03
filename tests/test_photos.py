"""Your photos as context: labelled references, multi-image composition and photo edits."""
import json

import pytest
from google.genai import types

from holiday_workshop.images import build_prompt, tiny_png
from holiday_workshop.photos import PLACE, SIDEKICK, STAR, extract_photos
from holiday_workshop.workflows import (action_figure, holiday_comic, holiday_legends, photo_booth,
                                       snow_globe, ugly_sweater)
from tests.fakes import Harness, SchemaLlm, final_output, install_services, messages


def msg(form: dict, *images: str) -> types.Content:
    return types.Content(role="user", parts=[
        types.Part(text=json.dumps(form)),
        *(types.Part.from_bytes(data=tiny_png(i), mime_type="image/png") for i in images)])


async def run(h: Harness, content: types.Content, new_session: bool = True):
    if new_session or h.session_id is None:
        s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
        h.session_id = s.id
    return await h._run(content)


def test_images_fill_slots_in_order_without_a_photos_list():
    got = extract_photos(msg({}, "a", "b"), [STAR, SIDEKICK, PLACE])
    assert list(got) == ["star", "sidekick"]


def test_photos_list_names_the_slots():
    got = extract_photos(msg({"photos": ["place", "star"]}, "a", "b"), [STAR, SIDEKICK, PLACE])
    assert got["place"].inline_data.data == tiny_png("a")
    assert got["star"].inline_data.data == tiny_png("b")


@pytest.mark.parametrize("form,images", [
    ({"photos": ["nope"]}, ["a"]), ({"photos": ["star", "star"]}, ["a", "b"]),
    ({}, ["a", "b", "c", "d"])])
def test_bad_slots_or_too_many_images_are_refused(form, images):
    with pytest.raises(ValueError):
        extract_photos(msg(form, *images), [STAR, SIDEKICK, PLACE])


def test_provider_prompt_labels_each_image_by_position():
    prompt = build_prompt("make a card", [object(), object()], [STAR.prompt_label, PLACE.prompt_label])
    assert prompt.startswith("- Image 1: The STAR")
    assert "- Image 2: The PLACE" in prompt and prompt.endswith("- Task: make a card")


LEGENDS = {
    "CharacterBrief": {"display_name": "Aurora Dash", "archetype": "spreadsheet elf",
                       "traits": ["fast"], "appearance": "red kit", "signature_move": "pivot"},
    "Stats": {"festive_spirit": 90, "sleigh_speed": 80, "gift_wrapping": 70,
              "snowball_accuracy": 60, "special_ability": "Turbo"},
    "Lore": {"card_title": "The Pivot", "origin_story": "Born in a spreadsheet. Very fast.",
             "catchphrase": "Sum it up!"},
}


async def test_trading_card_composes_star_sidekick_and_place():
    svc = install_services()
    h = Harness(holiday_legends.build(model_for=lambda r: SchemaLlm(calls=[], answers=LEGENDS)))
    events = await run(h, msg({"photos": ["star", "sidekick", "place"]}, "me", "dog", "office"))
    assert final_output(events) is not None
    call = svc.images.calls[0]
    assert call["n_refs"] == 3
    assert [lbl.split(":")[0] for lbl in call["labels"]] == ["The STAR", "The SIDEKICK", "The PLACE"]
    assert "Image 2 is in the shot" in call["prompt"] and "place in Image 3" in call["prompt"]
    assert (await h.artifact("your-sidekick.png")).inline_data.data == tiny_png("dog")


GLOBE = {
    "CreativeBrief": {"title": "Globe", "description": "d", "image_prompt": "a snow globe",
                      "color_palette": ["red"], "visual_style": "macro", "aspect_ratio": "4:5"},
    "Plaque": {"title": "Team Globe", "rhyme": "Snow\nGo"},
}


async def test_snow_globe_with_catalog_product_and_figurine_photo():
    svc = install_services()
    h = Harness(snow_globe.build(model_for=lambda r: SchemaLlm(calls=[], answers=GLOBE)))
    events = await run(h, msg({"product_id": "speedcat", "photos": ["figurines"]}, "team"))
    assert final_output(events) is not None
    call = svc.images.calls[0]
    # The Speedcat's bundled packshot comes first, then the figurines photo.
    assert call["n_refs"] == 2 and call["labels"][1].startswith("The FIGURINES")
    assert "the figurines around it" in call["prompt"]


async def test_action_figure_star_and_accessory():
    svc = install_services()
    answers = {"FigureSpec": {"figure": "red tracksuit", "accessories": ["mug", "b", "c"],
                              "box_colours": ["red"]},
               "BoxCopy": {"series": "S1", "slogan": "Go!", "blurb": "Fast."}}
    h = Harness(action_figure.build(model_for=lambda r: SchemaLlm(calls=[], answers=answers)))
    assert final_output(await run(h, msg({"photos": ["star", "accessory"]}, "me", "mug"))) is not None
    call = svc.images.calls[0]
    assert call["n_refs"] == 2 and "object in Image 2" in call["prompt"]


async def test_comic_draws_cast_from_photos():
    svc = install_services()
    answers = {
        "ComicScript": {"title": "Oops", "characters": "Cast 1 in red, Cast 2 in blue",
                        "panels": [{"scene": "s", "speaker": "Cast 1", "line": "Hi"}] * 4},
        "ComicLook": {"palette": ["red"], "setting": "office", "sports_twist": "hoop"}}
    h = Harness(holiday_comic.build(model_for=lambda r: SchemaLlm(calls=[], answers=answers)))
    assert final_output(await run(h, msg({}, "ana", "ben"))) is not None
    call = svc.images.calls[0]
    assert call["n_refs"] == 2
    assert "Cast 1 is drawn from Image 1; Cast 2 is drawn from Image 2" in call["prompt"]


async def test_ugly_sweater_on_your_pet():
    from tests.test_ugly_sweater import make_llm
    from tests.fakes import pending_requests
    svc = install_services()
    h = Harness(ugly_sweater.build(model_for=lambda r: make_llm()))
    events = await run(h, msg({"theme": "christmas"}, "corgi"))
    interrupt_id, inv, _ = pending_requests(events)[0]
    final = final_output(await h.resume(interrupt_id, inv, {"concept_id": "a", "cancel": False}))
    assert final is not None
    assert svc.images.calls[0]["n_refs"] == 1
    assert svc.images.calls[0]["labels"][0].startswith("The WEARER")


BOOTH = {"EditPlan": {"title": "Hat Trick", "edit_prompt": "Using Image 1, add a Santa hat.",
                      "caption": "Festive!"}}


async def test_photo_booth_edit_keeps_aspect_and_blends_add_ins():
    svc = install_services()
    h = Harness(photo_booth.build(model_for=lambda r: SchemaLlm(calls=[], answers=BOOTH)))
    result = final_output(await run(h, msg({"edit": "santa hat"}, "dog", "hat")))
    assert result["title"] == "Hat Trick"
    call = svc.images.calls[0]
    assert call["aspect_ratio"] is None  # edits keep the input photo's shape
    assert call["n_refs"] == 2 and call["labels"][1].startswith("ADD-IN 1")
    assert call["model"] == "gemini-nano-banana-2.1"
    names = [a["filename"] for a in result["extra_artifacts"]]
    assert names[0] == "wipe-1.gif" and result["artwork"]["filename"] == "before-after-1.png"


async def test_photo_booth_multi_turn_edits_the_last_result():
    svc = install_services()
    h = Harness(photo_booth.build(model_for=lambda r: SchemaLlm(calls=[], answers=BOOTH)))
    await run(h, msg({"edit": "let it snow"}, "desk"))
    events = await run(h, types.Content(role="user", parts=[types.Part(text="now add string lights")]),
                       new_session=False)
    assert final_output(events) is not None
    assert len(svc.images.calls) == 2
    assert svc.images.calls[1]["operation_key"].endswith("/edit-2/1")  # a new paid slot, not a replay
    assert any("last result again" in m for m in messages(events))


async def test_photo_booth_without_a_photo_spends_nothing():
    svc = install_services()
    h = Harness(photo_booth.build(model_for=lambda r: SchemaLlm(calls=[], answers=BOOTH)))
    events = await h.start('{"edit": "santa hat"}')
    assert final_output(events) is None and svc.images.calls == []
    assert any("Attach a photo" in m for m in messages(events))
