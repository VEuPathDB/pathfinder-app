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
    joined_count,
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


_CHANGE_ROWS: dict[str, dict[str, Any]] = {
    "replace_step": {
        "label": "Replace Organism with P. vivax genes",
        "search_name": "GenesByTaxon",
        "display_name": "P. vivax genes",
        "parameters": {"organism": ["PvP01"]},
    },
    "remove_step": {"label": "Drop Organism"},
    "change_value": {
        "label": "Set organism to PvP01, PfHB3 in Organism",
        "parameters": {"organism": ["PvP01", "PfHB3"]},
    },
}


def _change(kind: str, **fields: Any) -> FollowUpRow:
    values: dict[str, Any] = {
        "kind": kind,
        "search_name": None,
        "operator": None,
        "target_step_id": "step_a",
        "target_name": "Organism",
        "target_revision": "abc",
        **_CHANGE_ROWS[kind],
        **fields,
    }
    return _row(**values)


@pytest.mark.parametrize("kind", sorted(_CHANGE_ROWS))
@pytest.mark.parametrize(
    "left_out", ["target_step_id", "target_name", "target_revision"]
)
def test_a_change_row_names_its_target_and_revision(kind: str, left_out: str) -> None:
    with pytest.raises(ValidationError, match="target step, its name and its revision"):
        _change(kind, **{left_out: None})


@pytest.mark.parametrize("kind", sorted(_CHANGE_ROWS))
def test_a_change_row_label_opens_with_the_words_code_builds(kind: str) -> None:
    row = _change(kind, label=_CHANGE_ROWS[kind]["label"] + " for the blood stages")
    assert row.label.startswith(row.opening())
    assert (
        row.opening()
        == {
            "replace_step": "Replace Organism with P. vivax genes",
            "remove_step": "Drop Organism",
            "change_value": "Set organism to PvP01, PfHB3 in Organism",
        }[kind]
    )


@pytest.mark.parametrize(
    ("kind", "label"),
    [
        ("replace_step", "Replace Organism with P. falciparum genes"),
        ("replace_step", "Drop Organism"),
        ("remove_step", "Drop Expression"),
        ("remove_step", "Keep those in Organism"),
        ("change_value", "Set organism to PfHB3 in Organism"),
        ("change_value", "Set organism to PvP01, PfHB3 in Expression"),
    ],
)
def test_a_change_row_label_that_says_another_action_is_refused(
    kind: str, label: str
) -> None:
    with pytest.raises(ValidationError, match=f"this {kind} row starts with"):
        _change(kind, label=label)


def test_a_replace_row_without_a_display_name_names_its_search() -> None:
    row = _change(
        "replace_step", display_name=None, label="Replace Organism with GenesByTaxon"
    )
    assert row.opening() == "Replace Organism with GenesByTaxon"


@pytest.mark.parametrize(
    ("operator", "expected"),
    [(CombineOp.INTERSECT, 30), (CombineOp.MINUS, 70), (CombineOp.UNION, 270)],
)
def test_the_joined_count_follows_the_operator(
    operator: CombineOp, expected: int
) -> None:
    assert joined_count(operator, root=100, search=200, held=30) == expected


def test_a_join_by_another_operator_has_no_count() -> None:
    with pytest.raises(ValueError, match="INTERSECT, UNION or MINUS"):
        joined_count(CombineOp.COLOCATE, root=100, search=200, held=30)


def test_a_replace_row_names_the_search_it_puts_in() -> None:
    with pytest.raises(ValidationError, match="replace_step row names its search"):
        _change("replace_step", search_name=None)


def test_a_change_value_row_names_a_value() -> None:
    with pytest.raises(ValidationError, match="change_value row names a value"):
        _change("change_value", parameters={})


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
    row = _change("remove_step", target_revision=step_revision(held, "step_a"))
    assert row.stale_against(held) is False
    assert row.stale_against(_steps("PvP01")) is True
    assert row.stale_against({}) is True


def test_an_add_step_row_is_never_stale() -> None:
    assert _row().stale_against({}) is False
