from __future__ import annotations

from typing import Any

import pytest
from langgraph.runtime import Runtime
from pydantic import ValidationError
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo

from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.single.agent import (
    a_check_may_send_back,
    build_single_agent,
)
from strategist.ai.single.model import LeadModelContext
from strategist.ai.single.rows import suggest_next_steps
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.modes import SINGLE_PHASE
from strategist.platform.model_keys import is_mock_deployment
from strategist.tests._support.agent_texts import held_tools
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests._support.strategy_judge_reply import judge_reply
from strategist.tests._support.streamed_model import streamed
from strategist.tests.unit.ai._single_turns import held_strategy
from strategist_scripted.models.played import FOLLOW_UP_QUESTION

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
            "questions": [_QUESTION] * questions if questions else None,
            "offer_finish": False,
        }
    )
    return validated


@pytest.mark.parametrize(("changes", "questions"), [(3, 1), (1, 3)])
def test_a_kind_outside_its_bounds_is_refused(changes: int, questions: int) -> None:
    with pytest.raises(ValidationError):
        _validated(changes, questions)


@pytest.mark.parametrize(
    ("changes", "questions"),
    [(0, 1), (1, 0), (2, 0), (1, 1), (2, 2)],
)
def test_up_to_two_changes_and_zero_to_two_questions_are_taken(
    changes: int, questions: int
) -> None:
    validated = _validated(changes, questions)
    taken_questions = validated["questions"] or []
    assert (len(validated["changes"]), len(taken_questions)) == (changes, questions)


async def test_suggest_next_steps_refuses_empty_offer() -> None:
    ctx = lead_run_context()
    with pytest.raises(ModelRetry, match="Offer at least one"):
        await suggest_next_steps(ctx, [], None, offer_finish=False)


def test_streaming_is_not_held_for_rows_after_strategy_check() -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.strategy_check_ran = True

    assert a_check_may_send_back(ctx.deps) is False


async def test_a_single_turn_can_reply_directly_without_suggest_next_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert is_mock_deployment() is True
    calls = 0

    def _counting_reply(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal calls
        del messages
        judged = judge_reply(info)
        if judged is not None:
            return judged
        calls += 1
        return ModelResponse(parts=[TextPart("Built it.")])

    def _model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(model=streamed(_counting_reply)),
            model_id="function:rowless",
            reasoning_effort=None,
        )

    install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _model)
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

    assert calls == 1
    assert update["domain"].exchanges[-1].reply == "Built it."
    assert tuple((r.kind, r.label) for r in update["domain"].follow_ups.rows) == (
        ("ask", FOLLOW_UP_QUESTION),
    )
