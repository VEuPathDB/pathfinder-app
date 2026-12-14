"""Behavioral invariants for rejecting redundant 0-added UNION commits."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode

from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftStepSummary,
    DraftWorkspace,
    redundant_commit_reason,
)


def _leaf_node(step_id: str, text: str = "kinase") -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="GenesByText",
        display_name=f"Search {text}",
        parameters={"text_expression": StringValue(value=text)},
    )


def _combine_node(
    step_id: str,
    left: StrategyStepNode,
    right: StrategyStepNode,
    operator: CombineOp = CombineOp.INTERSECT,
) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="__combine__",
        display_name=f"Combine {left.id} {operator.value} {right.id}",
        operator=operator,
        primary_input=left,
        secondary_input=right,
    )


def test_redundant_commit_reason_flags_zero_added_union_and_allows_non_redundant() -> (
    None
):
    ws = DraftWorkspace()
    ast_shared = _combine_node(
        "d15", _leaf_node("d1", "secreted"), _leaf_node("d5", "blood")
    )
    ast_superset = _combine_node(
        "d19", ast_shared, _leaf_node("d8", "epitope"), CombineOp.INTERSECT
    )
    ast_subset = _combine_node(
        "d16", ast_superset, _leaf_node("d7", "pinpis"), CombineOp.INTERSECT
    )
    ast_redundant_union = _combine_node(
        "d23", ast_superset, ast_subset, CombineOp.UNION
    )
    ast_useful_union = _combine_node(
        "d24", ast_superset, _leaf_node("d9", "surface"), CombineOp.UNION
    )

    entries = (
        ("d1", _leaf_node("d1", "secreted"), 479, None, None),
        ("d5", _leaf_node("d5", "blood"), 2719, None, None),
        ("d7", _leaf_node("d7", "pinpis"), 2601, None, None),
        ("d8", _leaf_node("d8", "epitope"), 912, None, None),
        ("d9", _leaf_node("d9", "surface"), 60, None, None),
        ("d15", ast_shared, 1219, "d1", "d5"),
        ("d19", ast_superset, 294, "d15", "d8"),
        ("d16", ast_subset, 124, "d19", "d7"),
        ("d23", ast_redundant_union, 294, "d19", "d16"),
        ("d24", ast_useful_union, 320, "d19", "d9"),
    )
    for handle, ast, total, left_h, right_h in entries:
        kind = "leaf" if ast.operator is None else "combine"
        ws.add(
            DraftEntry(
                summary=DraftStepSummary(
                    handle=handle,
                    kind=kind,
                    label=handle,
                    operator=ast.operator,
                    left_handle=left_h,
                    right_handle=right_h,
                    total_count=total,
                    added_count=(
                        0 if handle == "d23" else (26 if handle == "d24" else None)
                    ),
                ),
                ast=ast,
                record_keys=frozenset(),
                gene_ids=frozenset(),
                samples_by_id={},
            )
        )

    redundant_tree, _ = ws.materialize_for_commit("d23")
    reason = redundant_commit_reason(ws, "d23", redundant_tree)
    assert reason is not None
    assert "d23" in reason
    assert "d19" in reason

    useful_tree, _ = ws.materialize_for_commit("d24")
    assert redundant_commit_reason(ws, "d24", useful_tree) is None
