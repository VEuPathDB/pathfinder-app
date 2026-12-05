from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from langgraph.runtime import Runtime
from pydantic import ValidationError
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)
from pydantic_ai.tools import DeferredToolRequests

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.single.agent import (
    a_check_may_send_back,
    build_single_agent,
    end_on_rows,
)
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.agent_texts import held_tools
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests.unit.ai._single_turns import held_strategy

_ROW: dict[str, Any] = {
    "label": "Drop the first search",
    "kind": "remove_step",
    "target_step_id": "a",
}


def _validated(count: int) -> dict[str, Any]:
    tool = held_tools(build_single_agent())["suggest_next_steps"]
    validated: dict[str, Any] = tool.function_schema.validator.validate_python(
        {"rows": [_ROW] * count, "offer_finish": False}
    )
    return validated


@pytest.mark.parametrize("count", [0, 1, 5])
def test_a_row_count_outside_two_to_four_is_refused(count: int) -> None:
    with pytest.raises(ValidationError):
        _validated(count)


@pytest.mark.parametrize("count", [2, 4])
def test_two_to_four_rows_are_taken(count: int) -> None:
    assert len(_validated(count)["rows"]) == count


def test_a_reply_with_no_rows_this_turn_is_sent_back() -> None:
    ctx = lead_run_context(strategy_session=held_strategy())

    with pytest.raises(ModelRetry, match="suggest_next_steps"):
        end_on_rows(ctx, "Built it.")


def test_a_reply_that_leaves_no_strategy_owes_no_rows() -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.strategy_check_ran = True

    assert end_on_rows(ctx, "Which organism do you mean?") == (
        "Which organism do you mean?"
    )
    assert a_check_may_send_back(ctx.deps) is False


def test_a_reply_after_rows_this_turn_stands() -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.rows_offered = True

    assert end_on_rows(ctx, "Built it.") == "Built it."


def test_a_parked_card_needs_no_rows() -> None:
    parked = DeferredToolRequests()

    assert end_on_rows(lead_run_context(), parked) is parked


_REMOVE_ROWS: dict[str, Any] = {
    "rows": [
        {"label": f"Drop step {step}", "kind": "remove_step", "target_step_id": step}
        for step in ("a", "b")
    ],
    "offer_finish": False,
}


def _answer(messages: list[ModelMessage]) -> TextPart | ToolCallPart:
    answered = any(isinstance(m, ModelResponse) for m in messages)
    rows_returned = any(isinstance(p, ToolReturnPart) for p in messages[-1].parts)
    if answered and not rows_returned:
        return ToolCallPart("suggest_next_steps", _REMOVE_ROWS, tool_call_id="rows-1")
    return TextPart("Built it.")


def _reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    judged = judge_reply(info)
    if judged is not None:
        return judged
    return ModelResponse(parts=[_answer(messages)])


async def _stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str | DeltaToolCalls]:
    del info
    match _answer(messages):
        case TextPart(content=content):
            yield content
        case ToolCallPart() as call:
            yield {
                0: DeltaToolCall(
                    name=call.tool_name,
                    json_args=json.dumps(call.args),
                    tool_call_id=call.tool_call_id,
                )
            }


def _rowless_model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(_reply, stream_function=_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id="function:rowless",
        reasoning_effort=None,
    )


async def test_a_single_turn_that_replies_without_rows_is_sent_to_offer_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _rowless_model)
    state = explore_state("How many genes is that?").model_copy(
        update={"mode": "build"}
    )
    runtime = Runtime(
        context=turn_runtime(
            user_id=state.user_id,
            strategy_session=held_strategy(),
        )
    )

    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    update = update_of(await node(state, runtime=runtime))

    stored = update["domain"].follow_ups.rows
    assert tuple(row.label for row in stored) == ("Drop step a", "Drop step b")
