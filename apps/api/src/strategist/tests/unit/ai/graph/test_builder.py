from __future__ import annotations

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START
from langgraph.graph.state import CompiledStateGraph

from strategist.ai.graph.builder import build_strategist_graph
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState


@pytest.fixture
def compiled_graph() -> CompiledStateGraph[
    PipelineState,
    Context,
    PipelineState,
    PipelineState,
]:
    return build_strategist_graph(checkpointer=InMemorySaver())


def test_graph_has_the_route_and_every_agent(
    compiled_graph: CompiledStateGraph[
        PipelineState,
        Context,
        PipelineState,
        PipelineState,
    ],
) -> None:
    nodes = set(compiled_graph.get_graph().nodes.keys())
    expected = {
        START,
        END,
        "route",
        "apply_row",
        "lead",
        "explore",
        "single",
        "finalize_turn",
    }
    assert expected.issubset(nodes), nodes


def test_the_graph_starts_at_the_route(
    compiled_graph: CompiledStateGraph[
        PipelineState,
        Context,
        PipelineState,
        PipelineState,
    ],
) -> None:
    edges = compiled_graph.get_graph().edges
    targets_from_start = {e.target for e in edges if e.source == START}
    assert targets_from_start == {"route"}


def test_the_route_reaches_every_agent(
    compiled_graph: CompiledStateGraph[
        PipelineState,
        Context,
        PipelineState,
        PipelineState,
    ],
) -> None:
    edges = compiled_graph.get_graph().edges
    targets_from_route = {e.target for e in edges if e.source == "route"}
    assert targets_from_route == {"lead", "explore", "single", "apply_row"}


def test_a_clicked_row_goes_on_to_the_single_agent(
    compiled_graph: CompiledStateGraph[
        PipelineState,
        Context,
        PipelineState,
        PipelineState,
    ],
) -> None:
    edges = compiled_graph.get_graph().edges
    assert {e.target for e in edges if e.source == "apply_row"} == {"single"}


def test_compiled_graph_records_state_schema_with_checkpointer(
    compiled_graph: CompiledStateGraph[
        PipelineState,
        Context,
        PipelineState,
        PipelineState,
    ],
) -> None:
    assert compiled_graph.checkpointer is not None
    assert getattr(compiled_graph, "context_schema", None) is not None
