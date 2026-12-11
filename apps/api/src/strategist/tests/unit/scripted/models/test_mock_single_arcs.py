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
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo
from pydantic_ai.tools import ToolDefinition

from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.single.rows import FollowUpRowIn
from strategist_scripted.models import STRATEGIST_SCRIPT
from strategist_scripted.models.single_arcs import (
    EXPLORE_EXPORT_ARC,
    LOOPED_READ,
    PICKED_REPLY,
    SINGLE_ECHO,
    single_build,
    single_echo,
    single_read_loop,
    single_remember,
    single_row,
    single_signal,
)

_ROWS = TypeAdapter(list[FollowUpRowIn])


def test_the_remember_arc_asks_to_keep_a_preference_then_checks() -> None:
    bind_scripted_scope("plasmodb", "keep 3D7 [[arc:remember]]")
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
    assert second.tool_name == "check_strategy"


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


@pytest.mark.parametrize("arc", [single_build, single_signal, single_row])
def test_an_arc_offers_rows_and_checks_the_strategy_before_its_reply(
    arc: Callable[[list[ModelMessage]], ToolCallPart | TextPart],
) -> None:
    assert _played_calls(arc)[-2:] == ["suggest_next_steps", "check_strategy"]


def test_single_signal_builds_signal_peptide_search_and_follows_up() -> None:
    bind_scripted_scope("vectorbase", "find signal peptides [[arc:single-signal]]")
    asked: list[ModelMessage] = [
        ModelRequest(
            parts=[UserPromptPart("find signal peptides [[arc:single-signal]]")]
        )
    ]
    first = single_signal(asked)
    assert isinstance(first, ToolCallPart)
    assert (first.tool_name, first.args_as_dict()) == (
        "build_strategy",
        {
            "root": {
                "searchName": "GenesWithSignalPeptide",
                "parameters": {
                    "organism": ["Anopheles gambiae PEST"],
                    "signalp_version": "SignalP-6.0",
                },
            }
        },
    )
    assert _played_calls(single_signal) == [
        "build_strategy",
        "suggest_next_steps",
        "check_strategy",
    ]


def test_the_echo_offers_no_rows_until_it_is_sent_back() -> None:
    assert "suggest_next_steps" not in _played_calls(single_echo)


def test_the_remember_arc_ends_on_its_question() -> None:
    assert _played_calls(single_remember) == [
        "remember",
        "check_strategy",
        "suggest_next_steps",
    ]


def test_the_echo_replies_with_the_plan_its_instructions_pin() -> None:
    pinned = (
        "The researcher picked this plan.\n- structure: the current strategy MINUS p"
    )
    asked: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("Build onto this strategy: p")])
    ]
    first = single_echo(asked)
    assert isinstance(first, ToolCallPart)
    checked: list[ModelMessage] = [
        *asked,
        ModelResponse(parts=[first]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name=first.tool_name,
                    content="matches",
                    tool_call_id=first.tool_call_id,
                )
            ],
            instructions=pinned,
        ),
    ]

    reply = single_echo(checked)

    assert first.tool_name == "check_strategy"
    assert reply == TextPart(
        content=f"{PICKED_REPLY} - structure: the current strategy MINUS p"
    )


def test_the_echo_with_no_pinned_plan_builds_nothing() -> None:
    asked: list[ModelMessage] = [ModelRequest(parts=[UserPromptPart("hello")])]
    first = single_echo(asked)
    assert isinstance(first, ToolCallPart)
    checked: list[ModelMessage] = [
        *asked,
        ModelResponse(parts=[first]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    tool_name=first.tool_name,
                    content="matches",
                    tool_call_id=first.tool_call_id,
                )
            ],
            instructions="No plan is pinned.",
        ),
    ]

    assert single_echo(checked) == TextPart(content=SINGLE_ECHO)


@pytest.mark.parametrize(
    "arc_name",
    ["explore", "explore-no-reading", "explore-one-reading", "explore-onto"],
)
def test_explore_arcs_route_to_single_echo(arc_name: str) -> None:
    bind_scripted_scope("plasmodb", f"Explain this [[arc:{arc_name}]]")
    info = AgentInfo(
        function_tools=[ToolDefinition(name="suggest_next_steps")],
        allow_text_output=True,
        output_tools=[],
        model_settings=None,
        model_request_parameters=ModelRequestParameters(),
        instructions=None,
    )
    part = STRATEGIST_SCRIPT.response_part(
        [ModelRequest(parts=[UserPromptPart(f"Explain this [[arc:{arc_name}]]")])],
        info,
    )
    assert isinstance(part, ToolCallPart)
    assert part.tool_name == "check_strategy"


def test_explore_export_arc_exports_and_offers_rows_on_single() -> None:
    bind_scripted_scope("plasmodb", f"Export [[arc:{EXPLORE_EXPORT_ARC}]]")
    info = AgentInfo(
        function_tools=[ToolDefinition(name="suggest_next_steps")],
        allow_text_output=True,
        output_tools=[],
        model_settings=None,
        model_request_parameters=ModelRequestParameters(),
        instructions=None,
    )
    part = STRATEGIST_SCRIPT.response_part(
        [ModelRequest(parts=[UserPromptPart(f"Export [[arc:{EXPLORE_EXPORT_ARC}]]")])],
        info,
    )
    assert isinstance(part, ToolCallPart)
    assert part.tool_name == "export_result"
