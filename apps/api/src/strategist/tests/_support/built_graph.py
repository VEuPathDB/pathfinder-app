from __future__ import annotations

from veupathdb.domain.strategy import StepKind, StrategyStep

from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.session import StrategyGraph


def one_search_built(
    site_id: str, search_name: str, count: int
) -> tuple[StrategyGraph, BuiltCounts]:
    graph = StrategyGraph("g1", search_name, site_id)
    graph.steps = {
        "s1": StrategyStep(id="s1", kind=StepKind.SEARCH, search_name=search_name)
    }
    graph.recompute_roots()
    return graph, BuiltCounts(by_step={"s1": count}, root_id="s1")
