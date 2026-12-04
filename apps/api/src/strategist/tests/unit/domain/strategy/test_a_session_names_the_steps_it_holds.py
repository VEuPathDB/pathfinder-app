from __future__ import annotations

from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.domain.strategy.session import StrategyGraph, StrategySession


def test_a_session_names_every_step_its_graph_holds() -> None:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    graph.steps.update(
        flatten_tree(StrategyStepNode(id="step_a", search_name="GenesByTaxon"))
    )
    session.add_graph(graph)

    assert session.step_ids() == frozenset({"step_a"})


def test_a_session_with_no_graph_holds_no_step() -> None:
    assert StrategySession(site_id="plasmodb").step_ids() == frozenset()
