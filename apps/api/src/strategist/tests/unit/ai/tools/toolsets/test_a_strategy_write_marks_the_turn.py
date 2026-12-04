from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.toolsets.function import FunctionToolset
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StepKind,
    StrategyStep,
)

from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.toolsets._strategy_writes import StrategyWritesToolset
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with


@dataclass
class _Deps:
    strategy_session: StrategySession
    turn_markers: TurnMarkers = field(default_factory=TurnMarkers)


def _push(ctx: RunContext[_Deps]) -> str:
    ensure_sync_state(ctx.deps.strategy_session).wdk_step_ids["a"] = 9002
    return "pushed"


def _edit(ctx: RunContext[_Deps]) -> str:
    graph = ctx.deps.strategy_session.graph
    assert graph is not None
    graph.steps["a"].search_name = "GenesByText"
    return "edited"


def _add(ctx: RunContext[_Deps]) -> str:
    graph = ctx.deps.strategy_session.graph
    assert graph is not None
    graph.steps["b"] = StrategyStep(
        id="b", kind=StepKind.SEARCH, search_name="GenesByText", display_name="Text"
    )
    graph.recompute_roots()
    return "added"


def _drop(ctx: RunContext[_Deps]) -> str:
    graph = ctx.deps.strategy_session.graph
    assert graph is not None
    del graph.steps["b"]
    graph.recompute_roots()
    return "dropped"


def _combine(ctx: RunContext[_Deps]) -> str:
    graph = ctx.deps.strategy_session.graph
    assert graph is not None
    graph.steps["c"] = StrategyStep(
        id="c",
        kind=StepKind.COMBINE,
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input_id="a",
        secondary_input_id="b",
    )
    graph.recompute_roots()
    return "combined"


def _note(ctx: RunContext[_Deps]) -> str:
    del ctx
    return "noted"


def _refused_after_a_push(ctx: RunContext[_Deps]) -> str:
    _push(ctx)
    msg = "the site refused the step"
    raise ModelRetry(msg)


def _fold(ctx: RunContext[_Deps]) -> str:
    _push(ctx)
    return "read"


def _scripted(calls: list[str]) -> FunctionModel:
    def respond(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        made = sum(isinstance(m, ModelResponse) for m in messages)
        if made < len(calls):
            return ModelResponse(parts=[ToolCallPart(calls[made], {})])
        return ModelResponse(parts=[TextPart("done")])

    return FunctionModel(respond)


async def _run(calls: list[str]) -> TurnMarkers:
    deps = _Deps(strategy_session=session_with(leaf("a"), {"a": 9001}))
    tools = FunctionToolset[_Deps](
        [_push, _edit, _add, _drop, _combine, _note, _refused_after_a_push, _fold],
        max_retries=3,
    )
    agent = Agent(
        _scripted(calls),
        deps_type=_Deps,
        toolsets=[StrategyWritesToolset(wrapped=tools, reads=frozenset({"_fold"}))],
    )
    await agent.run("go on", deps=deps)
    return deps.turn_markers


@pytest.mark.parametrize(
    ("calls", "added"),
    [
        (["_add"], [("b", "Text")]),
        (["_add", "_drop"], []),
        (["_add", "_combine"], [("b", "Text")]),
        (["_edit"], []),
        (["_push"], []),
    ],
)
async def test_a_write_records_only_the_steps_it_added(
    calls: list[str], added: list[tuple[str, str]]
) -> None:
    markers = await _run(calls)

    assert [(s.step_id, s.search_display_name) for s in markers.added_searches] == added


@pytest.mark.parametrize(
    ("calls", "writes"),
    [
        (["_push"], 1),
        (["_edit"], 1),
        (["_push", "_edit"], 2),
        (["_note"], 0),
        (["_refused_after_a_push"], 1),
        (["_fold"], 0),
    ],
)
async def test_a_call_marks_the_turn_only_when_it_moved_the_strategy(
    calls: list[str], writes: int
) -> None:
    markers = await _run(calls)

    assert (markers.strategy_writes, markers.edited) == (writes, writes > 0)
