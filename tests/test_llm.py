import pytest
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from talent_scout.llm import StructuredOutputError, structured_call
from tests.fakes import ScriptedModel


class Colour(BaseModel):
    name: str


ASK = [HumanMessage("Name a colour.")]


def test_malformed_output_is_retried_with_the_error_shown():
    model = ScriptedModel({"Colour": [{"nam": "red"}, {"name": "red"}]})

    assert structured_call(model, Colour, ASK).name == "red"
    assert "name\n  Field required" in model.last_prompt


def test_a_fallback_model_gets_the_last_attempt():
    broken = ScriptedModel({"Colour": [{}]})
    backup = ScriptedModel({"Colour": [{"name": "blue"}]})

    assert structured_call(broken, Colour, ASK, fallback=backup).name == "blue"
    assert broken.calls("Colour") == 2


def test_a_model_that_cannot_be_reached_is_not_asked_again():
    down = ScriptedModel({"Colour": [ConnectionError("overloaded")]})
    backup = ScriptedModel({"Colour": [{"name": "blue"}]})

    assert structured_call(down, Colour, ASK, fallback=backup).name == "blue"
    assert down.calls("Colour") == 1


def test_raises_one_known_error_when_every_attempt_fails():
    with pytest.raises(StructuredOutputError, match="Colour"):
        structured_call(ScriptedModel({"Colour": [{}]}), Colour, ASK)
