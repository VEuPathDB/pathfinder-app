from __future__ import annotations

from veupathdb.domain.strategy import COMBINE_SEARCH_NAME, CombineOp, StrategyStepNode

from strategist.domain.step_membership import (
    implied_holdings,
)


def _leaf(step_id: str) -> StrategyStepNode:
    return StrategyStepNode(id=step_id, search_name=f"Search_{step_id}")


def _join(
    step_id: str, op: CombineOp, left: StrategyStepNode, right: StrategyStepNode
) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name=COMBINE_SEARCH_NAME,
        operator=op,
        primary_input=left,
        secondary_input=right,
    )


def test_a_transform_ends_the_steps_membership_reads() -> None:
    transformed = StrategyStepNode(
        id="t", search_name="GenesByOrthologs", primary_input=_leaf("a")
    )
    root = _join("root", CombineOp.INTERSECT, transformed, _leaf("b"))

    assert implied_holdings(root) == {"t": "in", "b": "in"}


def test_a_root_gene_is_in_what_it_intersects_and_out_of_what_it_subtracts() -> None:
    root = _join(
        "root",
        CombineOp.INTERSECT,
        _join("u", CombineOp.UNION, _leaf("e1"), _leaf("e2")),
        _join(
            "m",
            CombineOp.MINUS,
            _leaf("kept"),
            _join("x", CombineOp.UNION, _leaf("x1"), _leaf("x2")),
        ),
    )

    assert implied_holdings(root) == {
        "e1": None,
        "e2": None,
        "kept": "in",
        "x1": "out",
        "x2": "out",
    }
