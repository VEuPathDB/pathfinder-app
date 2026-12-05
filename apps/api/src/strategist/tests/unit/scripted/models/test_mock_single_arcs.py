from __future__ import annotations

from collections.abc import Callable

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

from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.single.rows import FollowUpRowIn
from strategist_scripted.models.single_arcs import (
    LOOPED_READ,
    single_build,
    single_echo,
    single_read_loop,
    single_remember,
    single_row,
)

_ROWS = TypeAdapter(list[FollowUpRowIn])


def test_the_echo_offers_rows_that_name_no_search() -> None:
    call = single_echo([ModelRequest(parts=[UserPromptPart("hi")])])

    assert isinstance(call, ToolCallPart)
    rows = _ROWS.validate_python(call.args_as_dict()["rows"])
    assert [(row.kind, row.search_name) for row in rows] == [
        ("other", None),
        ("other", None),
    ]


def test_the_remember_arc_asks_to_keep_a_preference_then_offers_rows() -> None:
    asked: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("keep 3D7 [[arc:remember]]")])
    ]
    first = single_remember(asked)
    assert isinstance(first, ToolCallPart)
    kept: list[ModelMessage] = [
        *asked,
        ModelResponse(parts=[first]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name="remember",
                    content="kept",
                    tool_call_id=first.tool_call_id,
                )
            ]
        ),
    ]

    second = single_remember(kept)

    assert (first.tool_name, first.args_as_dict()["kind"]) == ("remember", "preference")
    assert isinstance(second, ToolCallPart)
    assert second.tool_name == "suggest_next_steps"


def test_the_read_loop_sends_the_same_read_after_its_answer() -> None:
    asked: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("again [[arc:read-loop]]")])
    ]
    first = single_read_loop(asked)
    answered: list[ModelMessage] = [
        *asked,
        ModelResponse(parts=[first]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name=LOOPED_READ,
                    content=[],
                    tool_call_id=first.tool_call_id,
                )
            ]
        ),
    ]

    again = single_read_loop(answered)

    assert [(call.tool_name, call.args_as_dict()) for call in (first, again)] == [
        (LOOPED_READ, {}),
        (LOOPED_READ, {}),
    ]


def _played_calls(
    arc: Callable[[list[ModelMessage]], ToolCallPart | TextPart],
) -> list[str]:
    bind_scripted_scope("plasmodb", "go")
    messages: list[ModelMessage] = [ModelRequest(parts=[UserPromptPart("go")])]
    called: list[str] = []
    for _ in range(6):
        part = arc(messages)
        if isinstance(part, TextPart):
            return called
        called.append(part.tool_name)
        returned = ToolReturnPart(
            tool_name=part.tool_name, content="done", tool_call_id=part.tool_call_id
        )
        messages = [
            *messages,
            ModelResponse(parts=[part]),
            ModelRequest(parts=[returned]),
        ]
    pytest.fail("the arc never wrote its reply")


@pytest.mark.parametrize(
    "arc", [single_echo, single_build, single_row, single_remember]
)
def test_an_arc_offers_rows_and_checks_the_strategy_before_its_reply(
    arc: Callable[[list[ModelMessage]], ToolCallPart | TextPart],
) -> None:
    assert _played_calls(arc)[-2:] == ["suggest_next_steps", "check_strategy"]
