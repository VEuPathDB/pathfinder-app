"""An orphan-sibling delete keeps the combine and its other branch as their own
component, which ``StrategyAst.detached_roots`` holds and WDK never sees."""

from __future__ import annotations

import pytest
from veupathdb.domain.strategy import walk

from strategist.domain.strategy.operations import (
    DeleteResolution,
    DeleteStepOp,
)
from strategist.domain.strategy.operations.apply import ApplyError, apply_operation
from strategist.domain.strategy.session import StrategyGraph

from ._builders import combine, graph_with, leaf


def _pair_graph() -> StrategyGraph:
    return graph_with([combine("c", leaf("a"), leaf("b"))], record_type="transcript")


def _orphan(step_id: str) -> DeleteStepOp:
    return DeleteStepOp(step_id=step_id, resolution=DeleteResolution.ORPHAN_SIBLING)


class TestOrphanSiblingWire:
    def test_the_orphan_sibling_resolution_exists(self) -> None:
        assert DeleteResolution("orphan-sibling") is DeleteResolution.ORPHAN_SIBLING

    def test_orphan_sibling_parses_from_the_wire(self) -> None:
        op = DeleteStepOp.model_validate(
            {"kind": "deleteStep", "stepId": "b", "resolution": "orphan-sibling"}
        )

        assert op.resolution == DeleteResolution.ORPHAN_SIBLING


def _nested_graph() -> StrategyGraph:
    """``((a INTERSECT b) INTERSECT e)``."""
    inner = combine("c", leaf("a"), leaf("b"))
    return graph_with([combine("d", inner, leaf("e"))], record_type="transcript")


class TestOrphanSibling:
    def test_deletes_only_the_targets_subtree(self) -> None:
        graph = _pair_graph()

        result = apply_operation(graph, _orphan("b"))

        assert "b" not in graph.steps
        assert result.dropped_step_ids == ["b"]

    def test_keeps_the_combine_and_the_surviving_branch(self) -> None:
        graph = _pair_graph()

        apply_operation(graph, _orphan("b"))

        assert sorted(graph.steps) == ["a", "c"]

    def test_clears_the_slot_that_pointed_at_the_target(self) -> None:
        graph = _pair_graph()

        apply_operation(graph, _orphan("b"))

        step = graph.steps["c"]
        assert (step.secondary_input_id, step.operator) == (None, None)

    def test_detaches_the_parent_from_its_own_parent(self) -> None:
        graph = _nested_graph()

        apply_operation(graph, _orphan("b"))

        outer = graph.steps["d"]
        assert (outer.primary_input_id, outer.secondary_input_id) == ("e", None)
        assert "c" in graph.roots

    def test_the_orphaned_component_survives_serialization(self) -> None:
        """The survivors have somewhere to live, so the delete is written down."""
        graph = _nested_graph()

        apply_operation(graph, _orphan("b"))
        ast = graph.to_strategy_ast()

        assert ast is not None
        assert {node.id for node in ast.detached_roots} == {"c"}

    def test_every_surviving_step_is_still_represented(self) -> None:
        graph = _nested_graph()

        apply_operation(graph, _orphan("b"))
        ast = graph.to_strategy_ast()

        assert ast is not None
        seen = {node.id for node in walk(ast.root)}
        for detached in ast.detached_roots:
            seen |= {node.id for node in walk(detached)}
        assert seen == {"a", "c", "d", "e"}

    def test_promotes_the_survivor_when_the_primary_slot_is_cleared(self) -> None:
        graph = _pair_graph()

        apply_operation(graph, _orphan("a"))

        step = graph.steps["c"]
        assert (step.primary_input_id, step.secondary_input_id) == ("b", None)

    def test_deletes_the_whole_subtree_under_the_target(self) -> None:
        deep = combine("t", leaf("t1"), leaf("t2"))
        graph = graph_with([combine("c", leaf("a"), deep)], record_type="transcript")

        result = apply_operation(graph, _orphan("t"))

        assert {"t", "t1", "t2"}.isdisjoint(graph.steps)
        assert set(result.dropped_step_ids) == {"t", "t1", "t2"}

    def test_a_root_level_step_has_no_combine_parent(self) -> None:
        graph = graph_with([leaf("a")], record_type="transcript")

        with pytest.raises(ApplyError):
            apply_operation(graph, _orphan("a"))

    def test_unknown_step_is_rejected(self) -> None:
        graph = _pair_graph()

        with pytest.raises(ApplyError):
            apply_operation(graph, _orphan("missing"))
