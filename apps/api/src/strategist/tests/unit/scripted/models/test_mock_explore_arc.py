from __future__ import annotations

from collections.abc import Iterator

import pytest
from pydantic import TypeAdapter
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo
from pydantic_ai.tools import ToolDefinition

from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist_scripted.models import STRATEGIST_SCRIPT
from strategist_scripted.models.arc import EXPLORE_ECHO
from strategist_scripted.models.explore_arc import (
    EXPLORE_ARC,
    FIRST_LABEL,
    NO_READING,
    ONE_READING,
    ONE_READING_ARC,
    ONTO_ARC,
    ONTO_LABEL,
    ONTO_READING,
    READINGS_REPLY,
    SECOND_LABEL,
)
from strategist_scripted.models.played import FOLLOW_UP_QUESTION
from strategist_scripted.models.registry import ARCS
from strategist_scripted.models.strategy_specs import SIGNAL_PEPTIDE

_EXPLORE_TOOLS = AgentInfo(
    function_tools=[ToolDefinition(name="propose_readings")],
    allow_text_output=True,
    output_tools=[],
    model_settings=None,
    model_request_parameters=ModelRequestParameters(),
    instructions=None,
)
_CALL = TypeAdapter(ToolCallPart)
_TEXT = TypeAdapter(TextPart)


@pytest.fixture
def prompt(request: pytest.FixtureRequest) -> Iterator[str]:
    said = str(request.param)
    bind_scripted_scope("plasmodb", said)
    yield said
    bind_scripted_scope("", "")


def _asked(said: str) -> list[ModelMessage]:
    return [ModelRequest(parts=[UserPromptPart(content=said)])]


def _after(
    messages: list[ModelMessage], call: ToolCallPart, content: object = "done"
) -> list[ModelMessage]:
    returned = ToolReturnPart(
        tool_name=call.tool_name, content=content, tool_call_id=call.tool_call_id
    )
    return [
        *messages,
        ModelResponse(parts=[call]),
        ModelRequest(parts=[returned]),
    ]


def _explore(messages: list[ModelMessage]) -> ToolCallPart | TextPart:
    return STRATEGIST_SCRIPT.response_part(messages, _EXPLORE_TOOLS)


def test_the_explore_arc_is_registered_under_its_name() -> None:
    assert {EXPLORE_ARC, ONE_READING_ARC, ONTO_ARC, "explore-no-reading"} <= set(ARCS)


@pytest.mark.parametrize(
    "prompt", ["Which genes carry a signal peptide? [[arc:explore]]"], indirect=True
)
def test_the_explore_arc_counts_two_readings_then_offers_a_question(
    prompt: str,
) -> None:
    messages = _asked(prompt)

    counted = _CALL.validate_python(_explore(messages))
    readings = counted.args_as_dict()["readings"]
    after_count = _after(messages, counted)
    offered = _CALL.validate_python(_explore(after_count))
    reply = _TEXT.validate_python(_explore(_after(after_count, offered)))

    assert counted.tool_name == "propose_readings"
    assert [
        [(s["label"], s["search_name"]) for s in r["searches"]] for r in readings
    ] == [[(FIRST_LABEL, SIGNAL_PEPTIDE)], [(SECOND_LABEL, "GenesByGeneType")]]
    assert (offered.tool_name, offered.args_as_dict()["questions"]) == (
        "suggest_questions",
        [FOLLOW_UP_QUESTION],
    )
    assert reply.content == READINGS_REPLY


@pytest.mark.parametrize(
    "prompt",
    ["I prefer SignalP 6.0. Which genes carry a signal peptide? [[arc:explore]]"],
    indirect=True,
)
def test_a_stated_preference_is_remembered_before_the_question(prompt: str) -> None:
    counted = _CALL.validate_python(_explore(_asked(prompt)))

    kept = _CALL.validate_python(_explore(_after(_asked(prompt), counted)))

    assert kept.tool_name == "remember"
    assert kept.args_as_dict()["kind"] == "preference"


@pytest.mark.parametrize(
    "prompt",
    ["What is known about this family? [[arc:explore-no-reading]]"],
    indirect=True,
)
def test_a_reply_with_no_reading_offers_a_question_then_text(prompt: str) -> None:
    asked = _CALL.validate_python(_explore(_asked(prompt)))
    reply = _TEXT.validate_python(_explore(_after(_asked(prompt), asked)))

    assert (asked.tool_name, reply.content) == ("suggest_questions", NO_READING)


@pytest.mark.parametrize(
    "prompt",
    ["Which genes carry a signal peptide? [[arc:explore-one-reading]]"],
    indirect=True,
)
def test_the_one_reading_arc_counts_it_then_replies(prompt: str) -> None:
    messages = _asked(prompt)

    counted = _CALL.validate_python(_explore(messages))
    readings = counted.args_as_dict()["readings"]
    after_count = _after(messages, counted)
    asked = _CALL.validate_python(_explore(after_count))
    reply = _TEXT.validate_python(_explore(_after(after_count, asked)))

    assert (counted.tool_name, asked.tool_name) == (
        "propose_readings",
        "suggest_questions",
    )
    assert [
        [(s["label"], s["search_name"]) for s in r["searches"]] for r in readings
    ] == [[(FIRST_LABEL, SIGNAL_PEPTIDE)]]
    assert reply.content == ONE_READING


@pytest.mark.parametrize("prompt", ["What does this search read?"], indirect=True)
def test_an_arc_with_no_explore_script_answers_with_the_echo(prompt: str) -> None:
    asked = _CALL.validate_python(_explore(_asked(prompt)))
    reply = _TEXT.validate_python(_explore(_after(_asked(prompt), asked)))

    assert (asked.tool_name, reply.content) == ("suggest_questions", EXPLORE_ECHO)


@pytest.mark.parametrize(
    "prompt",
    ["Which genes of my strategy carry a signal peptide? [[arc:explore-onto]]"],
    indirect=True,
)
def test_the_onto_arc_proposes_a_plan_onto_the_strategy(prompt: str) -> None:
    messages = _asked(prompt)

    counted = _CALL.validate_python(_explore(messages))
    after_count = _after(messages, counted)
    asked = _CALL.validate_python(_explore(after_count))
    reply = _TEXT.validate_python(_explore(_after(after_count, asked)))

    [reading] = counted.args_as_dict()["readings"]
    assert (reading["title"], reading["onto_strategy"]) == (ONTO_LABEL, "INTERSECT")
    assert [s["search_name"] for s in reading["searches"]] == [SIGNAL_PEPTIDE]
    assert (asked.tool_name, reply.content) == ("suggest_questions", ONTO_READING)
