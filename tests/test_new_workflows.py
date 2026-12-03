from holiday_workshop.workflows import action_figure, holiday_comic
from tests.fakes import Harness, SchemaLlm, final_output, install_services

PANELS = [{"scene": f"wide shot of the office, beat {i}", "speaker": "PM", "line": f"Line {i}!"} for i in range(1, 5)]
COMIC = {
    "ComicScript": {"title": "Secret Santa", "characters": "a PM in a red beanie; a designer in green",
                    "panels": PANELS},
    "ComicLook": {"palette": ["red", "cream"], "setting": "an open-plan studio with a sneaker wall",
                  "sports_twist": "a tiny hoop over the bin"},
}
FIGURE = {
    "FigureSpec": {"figure": "a sprinter in a red puffer", "accessories": ["headset", "mug", "tiny sneaker"],
                   "box_colours": ["red", "black"]},
    "BoxCopy": {"series": "Holiday Heroes Series 1", "slogan": "Now with turbo inbox!",
                "blurb": "Fixes printers with one glance."},
}


async def test_comic_letters_the_writers_exact_words_in_one_image():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=COMIC)
    h = Harness(holiday_comic.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"department": "Finance", "premise": "party playlist"}'))
    assert result["title"] == "Secret Santa"
    assert sorted(llm.calls) == ["ComicLook", "ComicScript"]
    assert len(svc.images.calls) == 1
    prompt = svc.images.calls[0]["prompt"]
    assert all(f'"Line {i}!"' in prompt for i in range(1, 5))
    assert "exact words given in quotes" in prompt  # TEXT_ONLY_MARKS, not the no-text guard
    assert svc.images.calls[0]["aspect_ratio"] == "1:1"
    assert result["extra_artifacts"][0]["filename"] == "panels.gif"


async def test_action_figure_boxes_the_name_and_slogan():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=FIGURE)
    h = Harness(action_figure.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"figure_name": "Captain Cocoa", "job": "IT help desk"}'))
    assert result["title"] == "Captain Cocoa"
    prompt = svc.images.calls[0]["prompt"]
    assert '"CAPTAIN COCOA"' in prompt and '"Now with turbo inbox!"' in prompt
    assert result["artwork"]["filename"] == "figure-card.png"
    assert result["extra_artifacts"][0]["filename"] == "unboxing.gif"


async def test_plain_text_still_runs():
    install_services()
    h = Harness(action_figure.build(model_for=lambda r: SchemaLlm(calls=[], answers=FIGURE)))
    assert final_output(await h.start("a figure of our team lead")) is not None


async def test_action_figure_takes_your_flair_and_a_pet_sidekick():
    """Your slogan and box colours are used word for word; pose, finish, flair and photos reach the prompt."""
    import json
    from google.genai import types
    from holiday_workshop.images import tiny_png
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=FIGURE)
    h = Harness(action_figure.build(model_for=lambda r: llm))
    s = await h.sessions.create_session(app_name=h.app.name, user_id=h.user_id)
    h.session_id = s.id
    form = {"figure_name": "Biscuit", "flair": "a cape made of wrapping paper", "pose": "victory leap",
            "finish": "chrome edition", "slogan": "Fetch the deadline!", "box_colours": ["mint", "gold"],
            "photos": ["star", "sidekick", "accessory_2"]}
    msg = types.Content(role="user", parts=[types.Part(text=json.dumps(form)),
                                            *(types.Part.from_bytes(data=tiny_png(n), mime_type="image/png")
                                              for n in ("dog", "cat", "mug"))])
    result = final_output(await h._run(msg))
    assert result["description"].startswith("Fetch the deadline!")
    prompt = svc.images.calls[0]["prompt"]
    assert '"Fetch the deadline!"' in prompt and "mint, gold" in prompt
    assert "mid-air victory leap" in prompt and "mirror-chrome" in prompt
    assert "companion figure of the pet, toy or mascot in Image 2" in prompt
    assert "object in Image 3" in prompt
    assert svc.images.calls[0]["n_refs"] == 3
