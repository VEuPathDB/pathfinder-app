from __future__ import annotations

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from strategist.ai.graph.apply_row_node import apply_row_node
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.graph.nodes import finalize_turn_node
from strategist.ai.graph.plan_execute_node import make_plan_execute_node
from strategist.ai.graph.route_node import route_turn_node
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.single.agent import build_single_agent
from strategist.domain.modes import SINGLE_PHASE

__all__ = ["build_strategist_graph"]


def build_strategist_graph(
    checkpointer: BaseCheckpointSaver[Any],
) -> CompiledStateGraph[PipelineState, Context, PipelineState, PipelineState]:
    """The route checks the turn, the agent runs it, then the turn closes."""
    graph: StateGraph[PipelineState, Context, PipelineState, PipelineState] = (
        StateGraph(PipelineState, context_schema=Context)
    )
    graph.add_node("route", route_turn_node)
    graph.add_node("apply_row", apply_row_node)
    graph.add_node(
        "single",
        make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE),
    )
    graph.add_node(
        "plan_execute",
        make_plan_execute_node(build_agent=build_single_agent),
    )
    graph.add_node("finalize_turn", finalize_turn_node)
    graph.add_edge(START, "route")
    return graph.compile(checkpointer=checkpointer)
