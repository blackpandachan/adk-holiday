import pytest

from forever_festive.workflows import holiday_legends
from tests.fakes import Harness, SchemaLlm, final_output, install_services

ANSWERS = {
    "CharacterBrief": dict(display_name="Kris Kringle-Run", archetype="Snowfield Sprinter",
                           traits=["jolly", "fast"], appearance="red parka, gold-laced spikes",
                           signature_move="Candy Cane Dash"),
    "Stats": dict(festive_spirit=97, sleigh_speed=88, gift_wrapping=42, snowball_accuracy=75,
                  special_ability="Turbo Tinsel"),
    "Lore": dict(card_title="The Blizzard Bolt", origin_story="Born in a snow globe. Never stopped running.",
                 catchphrase="Catch me by New Year!"),
}


@pytest.fixture
def llm():
    return SchemaLlm(answers=ANSWERS, calls=[])


async def test_parallel_fan_out_join_renders_card_with_one_image(llm):
    svc = install_services()
    h = Harness(holiday_legends.build(model_for=lambda role: llm))
    events = await h.start('{"display_name": "Kringle", "archetype": "Snowfield Sprinter"}')

    result = final_output(events)
    assert result is not None, [e.model_dump(exclude_none=True) for e in events][-3:]
    assert result["challenge_id"] == "holiday_legends"
    # the employee's name wins over whatever the model returned
    assert result["title"] == "Kringle"
    assert sorted(llm.calls) == ["CharacterBrief", "Lore", "Stats"]
    # exactly one paid image, settled in the ledger
    assert len(svc.images.calls) == 1
    assert svc.ledger.wallet("emp-1")["used"] == 1
    card = await h.artifact("card.png", result["artwork"]["version"])
    assert card.inline_data.data[:8] == b"\x89PNG\r\n\x1a\n"


async def test_invalid_form_is_rejected_without_llm_or_image(llm):
    svc = install_services()
    h = Harness(holiday_legends.build(model_for=lambda role: llm))
    events = await h.start('{"display_name": "' + "x" * 200 + '"}')
    assert final_output(events) is None
    assert llm.calls == []
    assert svc.images.calls == []
