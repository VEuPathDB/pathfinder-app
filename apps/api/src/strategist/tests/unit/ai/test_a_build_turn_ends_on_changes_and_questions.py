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


_QUESTION = "Why do so many of these lack a fungal ortholog?"


def _validated(changes: int, questions: int) -> dict[str, Any]:
    tool = held_tools(build_single_agent())["suggest_next_steps"]
    validated: dict[str, Any] = tool.function_schema.validator.validate_python(
        {
            "changes": [_ROW] * changes,
            "questions": [_QUESTION] * questions,
            "offer_finish": False,
        }
    )
    return validated


@pytest.mark.parametrize(("changes", "questions"), [(3, 1), (1, 0), (1, 3)])
def test_a_kind_outside_its_bounds_is_refused(changes: int, questions: int) -> None:
    with pytest.raises(ValidationError):
        _validated(changes, questions)


@pytest.mark.parametrize(("changes", "questions"), [(0, 1), (1, 1), (2, 2)])
def test_up_to_two_changes_and_one_or_two_questions_are_taken(
    changes: int, questions: int
) -> None:
    validated = _validated(changes, questions)
    assert (len(validated["changes"]), len(validated["questions"])) == (
        changes,
        questions,
    )


def test_a_reply_with_no_rows_this_turn_is_sent_back() -> None:
    ctx = lead_run_context(strategy_session=held_strategy())

    with pytest.raises(ModelRetry, match="suggest_next_steps"):
        end_on_rows(ctx, "Built it.")


def test_a_reply_that_leaves_no_strategy_still_owes_its_questions() -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.strategy_check_ran = True

    with pytest.raises(ModelRetry, match="questions"):
        end_on_rows(ctx, "Which organism do you mean?")
    assert a_check_may_send_back(ctx.deps) is True


def test_a_reply_after_rows_this_turn_stands() -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.rows_offered = True

    assert end_on_rows(ctx, "Built it.") == "Built it."


def test_a_parked_card_needs_no_rows() -> None:
    parked = DeferredToolRequests()

    assert end_on_rows(lead_run_context(), parked) is parked


_REMOVE_ROWS: dict[str, Any] = {
    "changes": [
        {"label": f"Drop step {step}", "kind": "remove_step", "target_step_id": step}
        for step in ("a", "b")
    ],
    "questions": [_QUESTION],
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
    assert tuple((row.kind, row.label) for row in stored) == (
        ("remove_step", "Drop step a"),
        ("remove_step", "Drop step b"),
        ("ask", _QUESTION),
    )
