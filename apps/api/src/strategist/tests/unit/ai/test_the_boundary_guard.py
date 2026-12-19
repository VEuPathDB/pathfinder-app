from __future__ import annotations

import pytest
from assistant_core.conversation.history import context_compaction
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryFeedbackPart,
    RetryInfo,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition

from strategist.tests._support.boundary_guard import (
    foreign_in_request,
    guard_the_model_boundary,
)
from strategist.tests._support.tool_names import served_tool_names


def _offering(*names: str) -> ModelRequestParameters:
    return ModelRequestParameters(
        function_tools=[ToolDefinition(name=name) for name in names]
    )


def _asked(text: str) -> list[ModelMessage]:
    return [ModelRequest(parts=[UserPromptPart(text)], instructions=text)]


def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del messages, info
    return ModelResponse(parts=[TextPart("done")])


@pytest.mark.foreign_tool_names("the test drives the guard itself")
async def test_the_guard_fails_a_name_the_request_does_not_offer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused = guard_the_model_boundary(monkeypatch)
    agent: Agent[None, str] = Agent(
        FunctionModel(_answer), instructions="call `export_study_subset` next"
    )

    with pytest.raises(AssertionError, match="export_study_subset"):
        await agent.run("go")

    assert refused == [
        (
            "A model request names tools it does not offer: "
            "[\"instructions names ['export_study_subset']\"]"
        )
    ]


def test_an_offered_description_names_only_offered_tools() -> None:
    parameters = ModelRequestParameters(
        function_tools=[
            ToolDefinition(
                name="build_strategy",
                description="build from the handle `write_phyletic_expression` returned",
            )
        ]
    )

    assert foreign_in_request(_asked("bind it"), parameters) == [
        "description of build_strategy names ['write_phyletic_expression']"
    ]


def test_the_guard_passes_a_name_the_request_offers() -> None:
    found = foreign_in_request(
        _asked("call `export_study_subset` next"), _offering("export_study_subset")
    )

    assert found == []


def test_the_guard_reads_only_parts_new_since_the_last_response() -> None:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("export it")]),
        ModelResponse(parts=[ToolCallPart("export_study_subset", {}, "c1")]),
        ModelRequest(
            parts=[
                ToolReturnPart("export_study_subset", "export_study_subset done", "c1")
            ]
        ),
        ModelResponse(parts=[TextPart("exported")]),
        ModelRequest(parts=[UserPromptPart("thanks")]),
    ]

    assert foreign_in_request(history, _offering()) == []


def test_the_guard_reads_a_turn_from_its_own_prompt() -> None:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("find readings")]),
        ModelResponse(parts=[TextPart("Called propose_readings with {}.")]),
        ModelRequest(
            parts=[
                UserPromptPart("propose_readings returned: 2 readings"),
                UserPromptPart("call `export_study_subset` next"),
            ]
        ),
    ]

    assert foreign_in_request(history, _offering()) == [
        "user prompt names ['export_study_subset']"
    ]


def test_the_guard_reads_every_result_before_a_turn_s_prompt() -> None:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("export it")]),
        ModelResponse(parts=[ToolCallPart("set_study_filters", {}, "c1")]),
        ModelRequest(
            parts=[
                ToolReturnPart("set_study_filters", "call `export_study_subset`", "c1"),
                UserPromptPart("thanks"),
            ]
        ),
    ]

    assert foreign_in_request(history, _offering("set_study_filters")) == [
        "tool return of set_study_filters names ['export_study_subset']"
    ]


@pytest.mark.parametrize("served", [True, False])
def test_a_research_name_counts_only_when_served(served: bool) -> None:
    names = sorted(served_tool_names())
    text = f"search with {names[0]}"

    found = foreign_in_request(_asked(text), _offering(*(names if served else [])))

    assert (found == []) is served


def test_the_guard_reads_a_retry_that_answers_no_call() -> None:
    history: list[ModelMessage] = [
        ModelRequest(
            parts=[
                RetryFeedbackPart(
                    content="call `export_study_subset` now",
                    retry=RetryInfo(cause="model_retry"),
                )
            ]
        )
    ]

    assert foreign_in_request(history, _offering()) == [
        "retry feedback names ['export_study_subset']"
    ]


def test_the_guard_reads_a_retry_that_answers_a_call() -> None:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("export it")]),
        ModelResponse(parts=[ToolCallPart("set_study_filters", {}, "c1")]),
        ModelRequest(
            parts=[
                ToolReturnPart(
                    "set_study_filters",
                    "call `export_study_subset` now",
                    "c1",
                    outcome="retried",
                )
            ]
        ),
    ]

    assert foreign_in_request(history, _offering("set_study_filters")) == [
        "retry of set_study_filters names ['export_study_subset']"
    ]


@pytest.mark.foreign_tool_names("the test drives the guard itself")
async def test_the_guard_passes_a_summary_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused = guard_the_model_boundary(monkeypatch)
    agent: Agent[None, str] = Agent(
        FunctionModel(_answer),
        capabilities=[
            context_compaction(
                target_tokens=500, reference_tools=frozenset({"get_search_overview"})
            )
        ],
    )
    history = _overviews(6)

    await agent.run("continue", message_history=history)

    assert refused == []


def _overviews(count: int) -> list[ModelMessage]:
    history: list[ModelMessage] = [ModelRequest(parts=[UserPromptPart("rank them")])]
    for n in range(count):
        call = ToolCallPart("get_search_overview", {"search_name": f"S{n}"}, f"c{n}")
        history += [
            ModelResponse(parts=[call]),
            ModelRequest(
                parts=[
                    ToolReturnPart(
                        tool_name="get_search_overview",
                        content="parameter " * 400,
                        tool_call_id=call.tool_call_id,
                    )
                ]
            ),
        ]
    return [*history, ModelResponse(parts=[TextPart("read them")])]
