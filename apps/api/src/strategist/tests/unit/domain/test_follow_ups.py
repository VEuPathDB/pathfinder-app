from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.domain.follow_ups import (
    FINISH_LABEL,
    FollowUpRow,
    FollowUpRows,
)
from strategist.domain.strategy.revision import step_revision


def _row(row_id: str = "r1", **fields: Any) -> FollowUpRow:
    values: dict[str, Any] = {
        "label": "Keep those expressed in blood stages",
        "kind": "add_step",
        "search_name": "GenesByRNASeqEvidence",
        "operator": CombineOp.INTERSECT,
        **fields,
    }
    return FollowUpRow(id=row_id, **values)


def _steps(organism: str = "Pf3D7") -> dict[str, Any]:
    return flatten_tree(
        StrategyStepNode(
            id="step_a",
            search_name="GenesByTaxon",
            parameters={"organism": StringValue(value=organism)},
        )
    )


def test_an_add_step_row_names_its_search_and_operator() -> None:
    with pytest.raises(ValidationError, match="search and its operator"):
        _row(search_name=None)
    with pytest.raises(ValidationError, match="search and its operator"):
        _row(operator=None)


@pytest.mark.parametrize(
    ("operator", "label"),
    [
        (CombineOp.INTERSECT, "Keep those expressed in blood stages"),
        (CombineOp.UNION, "Add genes expressed in blood stages"),
        (CombineOp.MINUS, "Remove those with a human ortholog"),
    ],
)
def test_an_add_step_label_says_what_its_operator_does(
    operator: CombineOp, label: str
) -> None:
    assert _row(operator=operator, label=label).label == label


@pytest.mark.parametrize(
    ("operator", "label"),
    [
        (CombineOp.INTERSECT, "Add genes expressed in blood stages"),
        (CombineOp.UNION, "Keep those expressed in blood stages"),
        (CombineOp.MINUS, "Keep those with a human ortholog"),
    ],
)
def test_an_add_step_label_that_says_another_operator_is_refused(
    operator: CombineOp, label: str
) -> None:
    with pytest.raises(ValidationError, match="starts with"):
        _row(operator=operator, label=label)


def test_an_add_step_row_joins_only_by_intersect_union_or_minus() -> None:
    with pytest.raises(ValidationError, match="INTERSECT, UNION or MINUS"):
        _row(operator=CombineOp.COLOCATE, label="Keep those near")


@pytest.mark.parametrize("kind", ["replace_step", "remove_step", "change_value"])
def test_a_change_row_names_its_target_and_revision(kind: str) -> None:
    fields: dict[str, Any] = {
        "label": "Change it",
        "kind": kind,
        "search_name": "GenesByTaxon",
        "operator": None,
        "parameters": {"organism": ["Pf3D7"]},
    }
    with pytest.raises(ValidationError, match="target step and its revision"):
        _row(**fields, target_revision="abc")
    with pytest.raises(ValidationError, match="target step and its revision"):
        _row(**fields, target_step_id="step_a")
    row = _row(**fields, target_step_id="step_a", target_revision="abc")
    assert (row.target_step_id, row.target_revision) == ("step_a", "abc")


def test_a_replace_row_names_the_search_it_puts_in() -> None:
    with pytest.raises(ValidationError, match="replace_step row names its search"):
        _row(
            kind="replace_step",
            search_name=None,
            operator=None,
            target_step_id="step_a",
            target_revision="abc",
        )


def test_a_change_value_row_names_a_value() -> None:
    with pytest.raises(ValidationError, match="change_value row names a value"):
        _row(
            kind="change_value",
            search_name=None,
            operator=None,
            target_step_id="step_a",
            target_revision="abc",
        )


def test_a_finish_row_says_the_finish_words_and_needs_nothing_else() -> None:
    row = _row(kind="finish", label=FINISH_LABEL, search_name=None, operator=None)
    assert (row.label, row.search_name, row.target_step_id) == (
        "Finish the rest with your best guesses",
        None,
        None,
    )
    with pytest.raises(ValidationError, match="finish row says"):
        _row(kind="finish", label="Finish it", search_name=None, operator=None)


def test_an_other_row_needs_no_search_and_no_target() -> None:
    row = _row(kind="other", label="Explain the score", search_name=None, operator=None)
    assert (row.kind, row.search_name, row.target_step_id) == (
        "other",
        None,
        None,
    )


def test_open_finds_a_row_by_id_and_nothing_for_another() -> None:
    rows = FollowUpRows().replaced_by([_row("r1"), _row("r2")])
    assert rows.open("r2") == _row("r2")
    assert rows.open("r9") is None


def test_replaced_by_drops_the_rows_shown_before() -> None:
    before = FollowUpRows().replaced_by([_row("r1"), _row("r2")])
    after = before.replaced_by([_row("r3")])
    assert (after.open("r1"), [r.id for r in after.rows]) == (None, ["r3"])


def test_ids_continue_across_replacements() -> None:
    first = FollowUpRows()
    assert first.ids_for(2) == ["r1", "r2"]
    second = first.replaced_by([_row("r1"), _row("r2")])
    assert second.ids_for(3) == ["r3", "r4", "r5"]


def test_without_closes_one_row_and_keeps_the_rest() -> None:
    rows = FollowUpRows().replaced_by([_row("r1"), _row("r2")]).without("r1")
    assert ([r.id for r in rows.rows], rows.open("r1"), rows.ids_for(1)) == (
        ["r2"],
        None,
        ["r3"],
    )


def test_two_rows_never_share_an_id() -> None:
    with pytest.raises(ValidationError, match="one id"):
        FollowUpRows().replaced_by([_row("r1"), _row("r1")])


def test_a_change_row_is_stale_once_its_step_moved() -> None:
    held = _steps("Pf3D7")
    row = _row(
        kind="remove_step",
        label="Remove the organism step",
        search_name=None,
        operator=None,
        target_step_id="step_a",
        target_revision=step_revision(held, "step_a"),
    )
    assert row.stale_against(held) is False
    assert row.stale_against(_steps("PvP01")) is True
    assert row.stale_against({}) is True


def test_an_add_step_row_is_never_stale() -> None:
    assert _row().stale_against({}) is False
