from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.spec import turn_input
from langgraph.checkpoint.memory import InMemorySaver
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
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
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from veupathdb.domain.strategy import CombineOp

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.graph import builder, explore_node, nodes, route_node
from strategist.ai.graph._lead_model import LeadModelContext
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.message_intent import flagged_intent
from strategist.domain.message_reading import MessageFlags
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.explore_turns import install_explore_doubles
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai._single_turns import (
    REPLACE_QUESTION,
    Asked,
    asked,
    held_strategy,
    stub_api,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI

__all__ = ["asked", "stub_api"]

_CALL = "call-build"
_ARGS: dict[str, Any] = {"root": {"searchName": "GenesByTaxon"}}
_BUILT = "Built it."


def _built(messages: list[ModelMessage]) -> bool:
    return any(
        isinstance(part, ToolReturnPart) and part.tool_name == "build_strategy"
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
    )


def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del info
    if _built(messages):
        return ModelResponse(parts=[TextPart(_BUILT)])
    return ModelResponse(
        parts=[ToolCallPart("build_strategy", _ARGS, tool_call_id=_CALL)]
    )


async def _stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str | DeltaToolCalls]:
    del info
    if _built(messages):
        yield _BUILT
        return
    yield {
        0: DeltaToolCall(
            name="build_strategy", json_args=json.dumps(_ARGS), tool_call_id=_CALL
        )
    }


def _model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(_answer, stream_function=_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id="function:build",
        reasoning_effort=None,
    )


@pytest.fixture
def single_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _model)

    async def _flags(*_args: object) -> ReadAhead:
        return ReadAhead(
            route="build", fingerprint="", intent=flagged_intent(MessageFlags())
        )

    async def _charge(*_args: object, **_kwargs: object) -> None:
        return None

    async def _no_message(**_kwargs: object) -> None:
        return None

    monkeypatch.setattr(route_node, "read_the_flags", _flags)
    monkeypatch.setattr(route_node, "charge_spend", _charge)
    monkeypatch.setattr(nodes, "write_turn_message", _no_message)
    monkeypatch.setattr(route_node, "get_stream_writer", lambda: lambda _p: None)


def _turn(conversation_id: UUID, user_id: UUID, **fields: Any) -> dict[str, Any]:
    return turn_input(
        PipelineState(
            conversation_id=conversation_id,
            user_id=user_id,
            site_id="plasmodb",
            mode="build",
            user_message_id=uuid4(),
            **fields,
        )
    )


async def _nodes(
    graph: Any, update: dict[str, Any], config: Any, context: Any
) -> list[str]:
    visited: list[str] = []
    async for chunk in graph.astream(
        update, config=config, context=context, stream_mode="updates"
    ):
        visited.extend(chunk)
    return visited


@pytest.mark.usefixtures("single_turn")
async def test_a_yes_to_a_parked_build_resumes_the_single_agent_and_replaces_once(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    conversation_id, user_id = uuid4(), uuid4()
    context = turn_runtime(
        strategy_session=session, user_id=user_id, build_agent="single"
    )
    graph = builder.build_strategist_graph(InMemorySaver())
    config: Any = {"configurable": {"thread_id": str(conversation_id)}}

    await _nodes(
        graph,
        _turn(conversation_id, user_id, user_prompt="Start over with every gene"),
        config,
        context,
    )
    park = (await graph.aget_state(config)).values["pending_approval"]
    assert (park.phase, park.tool_name, park.tool_call_id) == (
        SINGLE_PHASE,
        "build_strategy",
        _CALL,
    )

    resumed = await _nodes(
        graph,
        _turn(
            conversation_id,
            user_id,
            approval_responses={_CALL: ToolApprovalResponded(id="a-1", approved=True)},
        ),
        config,
        context,
    )

    graph_now = session.graph
    assert graph_now is not None
    assert (resumed, asked.summaries()) == (
        ["route", "single", "finalize_turn"],
        [REPLACE_QUESTION],
    )
    assert (len(graph_now.steps), {"a", "b", "c"} & set(graph_now.steps)) == (1, set())
    assert stub_api.created_searches() == ["GenesByTaxon"]


@pytest.mark.usefixtures("single_turn")
async def test_a_yes_after_the_site_s_strategy_moved_asks_again_through_the_graph(
    asked: Asked, stub_api: StubAPI
) -> None:
    session = held_strategy()
    conversation_id, user_id = uuid4(), uuid4()
    context = turn_runtime(
        strategy_session=session, user_id=user_id, build_agent="single"
    )
    graph = builder.build_strategist_graph(InMemorySaver())
    config: Any = {"configurable": {"thread_id": str(conversation_id)}}
    await _nodes(
        graph,
        _turn(conversation_id, user_id, user_prompt="Start over with every gene"),
        config,
        context,
    )
    held = session.graph
    assert held is not None
    held.steps["c"].operator = CombineOp.UNION

    await _nodes(
        graph,
        _turn(
            conversation_id,
            user_id,
            approval_responses={_CALL: ToolApprovalResponded(id="a-1", approved=True)},
        ),
        config,
        context,
    )

    park = (await graph.aget_state(config)).values["pending_approval"]
    assert (park.phase, park.tool_name, park.tool_call_id) == (
        SINGLE_PHASE,
        "build_strategy",
        _CALL,
    )
    assert (asked.summaries(), stub_api.created_searches(), set(held.steps)) == (
        [REPLACE_QUESTION, REPLACE_QUESTION],
        [],
        {"a", "b", "c"},
    )
