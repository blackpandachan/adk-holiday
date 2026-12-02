from forever_festive.workflows import snow_globe
from tests.fakes import Harness, SchemaLlm, final_output, install_services

ANSWERS = {
    "CreativeBrief": {"title": "Globe", "description": "d", "image_prompt": "a snow globe",
                      "color_palette": ["red"], "visual_style": "macro", "aspect_ratio": "1:1"},
    "Plaque": {"title": "Speedcat Snowfall", "rhyme": "Round and round the snowflakes go\nA sneaker dreams of Christmas snow"},
}


async def test_parallel_designer_and_poet_then_one_image():
    svc = install_services()
    llm = SchemaLlm(calls=[], answers=ANSWERS)
    h = Harness(snow_globe.build(model_for=lambda r: llm))
    result = final_output(await h.start('{"product_id": "speedcat", "dedication": "For Finance"}'))
    assert result["title"] == "Speedcat Snowfall"
    assert sorted(llm.calls) == ["CreativeBrief", "Plaque"]
    assert len(svc.images.calls) == 1
    assert svc.images.calls[0]["model"] == "gemini-3.1-flash-lite-image"


async def test_plain_text_works_and_surprises_a_product():
    svc = install_services()
    h = Harness(snow_globe.build(model_for=lambda r: SchemaLlm(calls=[], answers=ANSWERS)))
    result = final_output(await h.start("my team at a holiday party"))
    assert result is not None and len(svc.images.calls) == 1
