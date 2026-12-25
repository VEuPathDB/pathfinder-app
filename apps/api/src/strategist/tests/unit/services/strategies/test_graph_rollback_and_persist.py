"""Graph rollback restores metadata and sync state; persist prunes removed step IDs."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode, flatten_tree

from strategist.domain.strategy.session import StrategyGraph, StrategyHistoryEntry
from strategist.domain.strategy.step_words import StepWords
from strategist.persistence.models import ConversationStrategyView
from strategist.services.strategies.graph_rollback import graph_labels, restore_graph
from strategist.services.strategies.persist import _merge_agent_ast_into_current
from strategist.services.strategies.sync_state import WDKSyncState


def _leaf(step_id: str, organism: str = "P. falciparum 3D7") -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="GenesByTaxon",
        parameters={"organism": StringValue(value=organism)},
    )


def test_restore_graph_restores_metadata_and_sync_state() -> None:
    graph = StrategyGraph(graph_id="g1", name="Original", site_id="plasmodb")
    graph.description = "Initial"
    graph.record_type = "transcript"
    graph.last_step_id = "s1"
    graph.words = StepWords()
    graph.steps.update(flatten_tree(_leaf("s1")))
    graph.recompute_roots()
    old_ast = graph.to_strategy_ast()
    assert old_ast is not None
    graph.history = [StrategyHistoryEntry(description="a", strategy_ast=old_ast)]
    graph.unreadable_searches = {"BadSearch"}

    sync = WDKSyncState(
        step_counts={"s1": 42},
        wdk_step_ids={"s1": 1001},
        replaced_wdk_step_ids=[999],
        wdk_push_errors={"s1": "old"},
    )
    labels = graph_labels(graph, sync)

    graph.name = "Mutated"
    graph.description = "Dirty"
    graph.record_type = "isolate"
    graph.last_step_id = "s2"
    graph.history.append(StrategyHistoryEntry(description="d", strategy_ast=old_ast))
    graph.unreadable_searches.add("OtherBad")
    sync.step_counts["s2"] = 7
    sync.wdk_step_ids["s2"] = 2002
    sync.replaced_wdk_step_ids.append(1001)
    sync.wdk_push_errors["s2"] = "boom"

    restore_graph(graph, old_ast, labels, sync)

    assert graph.name == "Original"
    assert graph.description == "Initial"
    assert graph.record_type == "transcript"
    assert graph.last_step_id == "s1"
    assert len(graph.history) == 1
    assert graph.unreadable_searches == {"BadSearch"}
    assert list(graph.steps) == ["s1"]
    assert sync.step_counts == {"s1": 42}
    assert sync.wdk_step_ids == {"s1": 1001}
    assert sync.replaced_wdk_step_ids == [999]
    assert sync.wdk_push_errors == {"s1": "old"}


def test_merge_agent_ast_prunes_dead_wdk_step_ids() -> None:
    persisted = StrategyAst(
        record_type="transcript",
        root=_leaf("s1"),
        detached_roots=[_leaf("d1")],
        wdk_step_ids={"s1": 11, "d1": 22, "dead": 99},
    )
    current = ConversationStrategyView(
        strategy_ast=persisted.model_dump(
            by_alias=True, exclude_none=True, mode="json"
        ),
    )
    agent_ast = StrategyAst(
        record_type="transcript",
        root=_leaf("s1"),
        detached_roots=[_leaf("d1")],
        wdk_step_ids={"d1": 220, "ghost": 333},
    )

    merged = _merge_agent_ast_into_current(current, agent_ast)

    assert merged.wdk_step_ids == {"s1": 11, "d1": 220}
