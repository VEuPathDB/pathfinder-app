"""A Build turn shows one answer: a reply a check sends back never reaches the
stream, and a reply no check can send back still streams as it is written."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

import pytest
from langgraph.runtime import Runtime
from pydantic import JsonValue
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.graph.state import PipelineState
from strategist.ai.single import rows
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.check_strategy import JUDGE_VERDICT
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai._single_turns import held_strategy

_PIECE = 6
_FIRST = "Built it. The site reports 410 genes in the result."
_SECOND = "Your strategy finds 410 genes. The rows below refine it."
_ROWS: dict[str, Any] = {
    "changes": [
        {
            "label": "Drop the first search",
            "kind": "remove_step",
            "target_step_id": "a",
        },
        {
            "label": "Drop the second search",
            "kind": "remove_step",
            "target_step_id": "b",
        },
    ],
    "questions": ["Why do these genes carry a signal peptide?"],
    "offer_finish": False,
}
_OFFER = ToolCallPart("suggest_next_steps", _ROWS, tool_call_id="rows-1")
_MATCHES: dict[str, JsonValue] = {"matches_the_request": True}
_MISSING: dict[str, JsonValue] = {
    "matches_the_request": False,
    "mismatches": [
        {
            "kind": "missing_criterion",
            "detail": "No step finds exported proteins.",
            "asks_the_strategy_to_hold_it": True,
        }
    ],
}


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    installed = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: installed.payloads.append)
    return installed


def _answers(messages: list[ModelMessage]) -> int:
    return sum(isinstance(message, ModelResponse) for message in messages)


def _scripted(
    monkeypatch: pytest.MonkeyPatch,
    turns: Sequence[list[TextPart | ToolCallPart]],
    verdict: dict[str, JsonValue],
) -> list[str]:
    judged: list[str] = []

    def _parts(messages: list[ModelMessage]) -> list[TextPart | ToolCallPart]:
        return turns[min(_answers(messages), len(turns) - 1)]

    def _respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if any(tool.name == JUDGE_VERDICT for tool in info.output_tools):
            judged.append(JUDGE_VERDICT)
            return ModelResponse(parts=[ToolCallPart(JUDGE_VERDICT, verdict)])
        return ModelResponse(parts=_parts(messages))

    async def _stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        del info
        for index, part in enumerate(_parts(messages)):
            match part:
                case TextPart(content=text):
                    for at in range(0, len(text), _PIECE):
                        yield text[at : at + _PIECE]
                case ToolCallPart():
                    yield {
                        index: DeltaToolCall(
                            name=part.tool_name,
                            json_args=part.args_as_json_str(),
                            tool_call_id=part.tool_call_id,
                        )
                    }

    model = FunctionModel(_respond, stream_function=_stream, model_name="scripted")

    def _context(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(model=model),
            model_id="function:scripted",
            reasoning_effort=None,
        )

    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _context)
    return judged


def _build_state() -> PipelineState:
    return explore_state("Find genes with a signal peptide.").model_copy(
        update={"mode": "build"}
    )


async def _run_single(state: PipelineState) -> None:
    runtime = Runtime(
        context=turn_runtime(user_id=state.user_id, strategy_session=held_strategy())
    )
    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    await node(state, runtime=runtime)


def _streamed(doubles: ExploreDoubles) -> list[str]:
    parts: dict[str, str] = {}
    for delta in doubles.of_type("text-delta"):
        parts[delta["id"]] = parts.get(delta["id"], "") + delta["delta"]
    return list(parts.values())


async def test_a_direct_reply_without_rows_after_strategy_check_streams_as_written(
    monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles
) -> None:
    state = _build_state()
    state.turn_markers.strategy_check_ran = True
    _scripted(
        monkeypatch,
        [[TextPart(content=_SECOND)]],
        _MATCHES,
    )

    await _run_single(state)

    assert (
        len(doubles.of_type("text-delta")) > 1,
        _streamed(doubles),
        doubles.replies(),
    ) == (True, [_SECOND], [_SECOND])


async def test_a_reply_the_strategy_check_sends_back_is_never_streamed(
    monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles
) -> None:
    state = _build_state()
    state.turn_markers.rows_offered = True
    judged = _scripted(
        monkeypatch,
        [[TextPart(content=_FIRST)], [_OFFER], [TextPart(content=_SECOND)]],
        _MISSING,
    )

    await _run_single(state)

    assert (_streamed(doubles), doubles.replies(), judged) == (
        [_SECOND],
        [_SECOND],
        [JUDGE_VERDICT],
    )


async def test_a_reply_after_the_rows_and_the_check_streams_as_written(
    monkeypatch: pytest.MonkeyPatch, doubles: ExploreDoubles
) -> None:
    state = _build_state()
    state.turn_markers.strategy_check_ran = True
    _scripted(monkeypatch, [[_OFFER], [TextPart(content=_SECOND)]], _MATCHES)

    await _run_single(state)

    assert (
        len(doubles.of_type("text-delta")) > 1,
        _streamed(doubles),
        doubles.replies(),
    ) == (True, [_SECOND], [_SECOND])
