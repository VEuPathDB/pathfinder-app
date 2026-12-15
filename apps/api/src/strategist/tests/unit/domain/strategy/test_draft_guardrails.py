"""Tests for commit guardrails against unfactored subtree cloning in drafts."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode

from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftStepSummary,
    DraftWorkspace,
)
from strategist.domain.strategy.draft_guardrails import (
    duplicated_subtree_commit_reason,
)


def _leaf(step_id: str, text: str) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="GenesByText",
        display_name=text,
        parameters={"text_expression": StringValue(value=text)},
    )


def _combine(
    step_id: str,
    left: StrategyStepNode,
    right: StrategyStepNode,
    op: CombineOp = CombineOp.INTERSECT,
) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="__combine__",
        display_name=step_id,
        operator=op,
        primary_input=left,
        secondary_input=right,
    )


def _register(ws: DraftWorkspace, ast: StrategyStepNode, total: int) -> None:
    kind = "leaf" if ast.operator is None else "combine"
    ws.add(
        DraftEntry(
            summary=DraftStepSummary(
                handle=ast.id,
                kind=kind,
                label=ast.display_name or ast.id,
                operator=ast.operator,
                total_count=total,
            ),
            ast=ast,
            record_keys=frozenset(),
            gene_ids=frozenset(),
            samples_by_id={},
        )
    )


def test_duplicated_subtree_commit_reason_rejects_unfactored_multi_branch_union() -> (
    None
):
    ws = DraftWorkspace()
    # Build a 5-step shared exposure union d14 (3 leaves, 2 combines) + shared filters d13, d10.
    d1, d2, d3 = _leaf("d1", "sp"), _leaf("d2", "tm"), _leaf("d3", "lopit")
    d7, d16, d17 = _leaf("d7", "blood"), _leaf("d16", "gam"), _leaf("d17", "sporo")
    d13, d10 = _leaf("d13", "orth"), _leaf("d10", "var")
    d14_p = _combine("d14_p1", d1, d2, CombineOp.UNION)
    d14 = _combine("d14", d14_p, d3, CombineOp.UNION)

    d15 = _combine(
        "d15",
        _combine("d15_p2", _combine("d15_p1", d14, d7), d13),
        d10,
    )
    d18 = _combine(
        "d18",
        _combine("d18_p2", _combine("d18_p1", d14, d16), d13),
        d10,
    )
    d19 = _combine(
        "d19",
        _combine("d19_p2", _combine("d19_p1", d14, d17), d13),
        d10,
    )
    d20 = _combine(
        "d20", _combine("d20_p1", d15, d18, CombineOp.UNION), d19, CombineOp.UNION
    )

    for ast in (d1, d2, d3, d7, d16, d17, d13, d10, d14, d15, d18, d19, d20):
        _register(ws, ast, 100)

    tree, _ = ws.materialize_for_commit("d20")
    reason = duplicated_subtree_commit_reason("d20", tree)

    assert reason is not None
    assert "d20" in reason
    assert "14 cloned step(s)" in reason
    assert "d14" in reason
    assert "d13" in reason
    assert "d10" in reason
    assert "A & (B1 | B2)" in reason


def test_duplicated_subtree_commit_reason_allows_factored_and_small_reuses() -> None:
    ws = DraftWorkspace()
    a, b1, b2, c = (
        _leaf("d1", "sp"),
        _leaf("d2", "blood"),
        _leaf("d3", "gam"),
        _leaf("d4", "var"),
    )
    factored = _combine(
        "d6",
        _combine("d5", a, _combine("d7", b1, b2, CombineOp.UNION)),
        c,
    )
    _register(ws, a, 120)
    _register(ws, factored, 50)
    factored_tree, factored_counts = ws.materialize_for_commit("d6")
    assert factored_counts == {"d6": 50, "d1": 120}
    assert duplicated_subtree_commit_reason("d6", factored_tree) is None

    # Reusing a single leaf across two branches produces 1 clone <= 5 and stays allowed.
    small = _combine(
        "d8",
        _combine("d8a", a, b1),
        _combine("d8b", a, b2),
        CombineOp.UNION,
    )
    _register(ws, small, 50)
    small_tree, small_counts = ws.materialize_for_commit("d8")
    assert small_counts == {"d8": 50, "d1": 120, "d1_copy_2": 120}
    assert duplicated_subtree_commit_reason("d8", small_tree) is None
