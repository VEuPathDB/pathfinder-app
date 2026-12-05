from __future__ import annotations

import json
from collections.abc import AsyncIterator

import pytest
from langgraph.runtime import Runtime
from pydantic_ai import ApprovalRequired
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import explore_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.single import tools
from strategist.ai.single.agent import build_single_agent
from strategist.domain.modes import SINGLE_PHASE
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai._single_turns import (
    Asked,
    approved,
    asked,
    held_strategy,
    single_context,
    stub_api,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    leaf,
    session_with,
)

__all__ = ["asked", "stub_api"]

_CLEAR_ONE = "Clear the current strategy (1 step, 52 genes)?"
_CLEAR_THREE = "Clear the current strategy (3 steps, 410 genes)?"


def _lone_root() -> StrategySession:
    session = session_with(leaf("x"), {"x": 100})
    ensure_sync_state(session).step_counts = {"x": 52}
    return session


async def test_a_delete_of_the_lone_root_asks_and_writes_nothing(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = _lone_root()
    with pytest.raises(ApprovalRequired):
        await tools.delete_step(single_context(session), "x")

    graph = session.graph
    assert graph is not None
    assert (asked.summaries(), sorted(graph.steps), stub_api.named("delete_step")) == (
        [_CLEAR_ONE],
        ["x"],
        [],
    )


async def test_an_approved_delete_of_the_lone_root_empties_the_strategy(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = _lone_root()
    ctx = single_context(session)
    with pytest.raises(ApprovalRequired):
        await tools.delete_step(ctx, "x")

    await tools.delete_step(approved(ctx), "x")

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries()) == ([], [_CLEAR_ONE])


async def test_a_delete_of_a_step_under_a_combine_runs_at_once(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    await tools.delete_step(single_context(session), "b")

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries()) == (["a"], [])


async def test_a_clear_asks_and_keeps_every_step(asked: Asked) -> None:
    session = held_strategy()
    with pytest.raises(ApprovalRequired):
        await tools.clear_strategy(single_context(session))

    graph = session.graph
    assert graph is not None
    assert (asked.summaries(), sorted(graph.steps)) == (
        [_CLEAR_THREE],
        ["a", "b", "c"],
    )


_CLEAR_ARGS: dict[str, str] = {"reason": "to start over"}


def _clear_call(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del messages, info
    return ModelResponse(
        parts=[ToolCallPart("clear_strategy", _CLEAR_ARGS, tool_call_id="c-1")]
    )


async def _clear_stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[DeltaToolCalls]:
    del messages, info
    yield {
        0: DeltaToolCall(
            name="clear_strategy", json_args=json.dumps(_CLEAR_ARGS), tool_call_id="c-1"
        )
    }


def _clearing_model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(_clear_call, stream_function=_clear_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id="function:clear",
        reasoning_effort=None,
    )


async def test_a_single_turn_parks_the_clear_card(
    monkeypatch: pytest.MonkeyPatch, asked: Asked
) -> None:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _clearing_model)
    state = explore_state("Clear the current strategy").model_copy(
        update={"mode": "build"}
    )
    session = held_strategy()
    runtime = Runtime(
        context=turn_runtime(user_id=state.user_id, strategy_session=session)
    )

    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    park = update_of(await node(state, runtime=runtime))["pending_approval"]

    graph = session.graph
    assert graph is not None
    assert (park.phase, park.tool_name, sorted(graph.steps)) == (
        SINGLE_PHASE,
        "clear_strategy",
        ["a", "b", "c"],
    )
    assert "tool-approval-request" in doubles.types()
    assert asked.summaries() == [_CLEAR_THREE]
