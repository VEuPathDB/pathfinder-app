from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError
from veupathdb.domain.parameters import (
    FilterFacet,
    FilterValue,
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringMembers,
    StringValue,
)
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.follow_ups import (
    FINISH_LABEL,
    FollowUpRow,
    FollowUpRows,
    Question,
    ValueWords,
    change_words,
    joined_count,
    value_words,
)
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.value_binding import bind_values
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import suite_search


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
        (CombineOp.INTERSECT, "Keep only candidates with mapped IEDB epitope records"),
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


_TAXON = suite_search("search_genes_by_taxon")
_PERCENTILE = suite_search("search_genes_by_rnaseq_gomez_diaz_percentile")
_BERGHEI = {"organism": MultiPickValue(values=["Plasmodium berghei ANKA"])}


def _sheet(search: WDKSearch) -> list[ParameterInfo]:
    return sheet_of(list(search.parameters or []))


def _words(
    values: Mapping[str, ParamValue], sheet: list[ParameterInfo]
) -> list[ValueWords]:
    return value_words(bind_values(values, "held", sheet))


_CHANGE_ROWS: dict[str, dict[str, Any]] = {
    "replace_step": {
        "label": "Replace Organism with Organism (Organism: Plasmodium berghei ANKA)",
        "search_name": "GenesByTaxon",
        "parameters": {"organism": ["Plasmodium berghei ANKA"]},
        "action_words": "Replace Organism with Organism (Organism: Plasmodium berghei ANKA)",
    },
    "remove_step": {"label": "Drop Organism", "action_words": "Drop Organism"},
    "change_value": {
        "label": "Set Organism to Plasmodium berghei ANKA in Organism",
        "parameters": {"organism": ["Plasmodium berghei ANKA"]},
        "action_words": "Set Organism to Plasmodium berghei ANKA in Organism",
    },
}


def _change(kind: str, **fields: Any) -> FollowUpRow:
    values: dict[str, Any] = {
        "kind": kind,
        "search_name": None,
        "operator": None,
        "target_step_id": "step_a",
        "target_revision": "abc",
        **_CHANGE_ROWS[kind],
        **fields,
    }
    return _row(**values)


@pytest.mark.parametrize("kind", sorted(_CHANGE_ROWS))
@pytest.mark.parametrize(
    "left_out", ["target_step_id", "action_words", "target_revision"]
)
def test_a_change_row_names_its_target_its_words_and_revision(
    kind: str, left_out: str
) -> None:
    with pytest.raises(
        ValidationError, match="target step, its action words and its revision"
    ):
        _change(kind, **{left_out: None})


@pytest.mark.parametrize(
    ("kind", "words"),
    [
        ("replace_step", "Drop Organism"),
        ("remove_step", "Set Organism to x in Organism"),
        ("change_value", "Replace Organism with Organism"),
    ],
)
def test_action_words_of_another_kind_are_refused(kind: str, words: str) -> None:
    with pytest.raises(ValidationError, match=f"a {kind} row's action words open"):
        _change(kind, label=words, action_words=words)


def test_the_value_words_are_the_display_names_the_sheet_gives() -> None:
    values: dict[str, ParamValue] = {
        "protein_coding_only": SinglePickValue(value="yes"),
        "min_expression_percentile": StringValue(value="50"),
    }
    assert _words(values, _sheet(_PERCENTILE)) == [
        ValueWords(parameter="Protein Coding Only", value="protein coding"),
        ValueWords(parameter="Minimum expression percentile", value="50"),
    ]


def test_a_filter_value_names_its_fields_by_their_display_names() -> None:
    samples = ParameterInfo.model_validate(
        {
            "name": "ref_samples",
            "display_name": "Reference samples",
            "type": "filter",
            "required": True,
            "is_visible": True,
            "site_set": False,
            "help": "",
            "filter_fields": [
                FilterFacet(
                    term="VAR_36c1c67a",
                    display="Sample type",
                    parent=None,
                    type="string",
                    is_range=False,
                    units=None,
                    precision=0,
                    members=["blood", "liver"],
                )
            ],
        }
    )
    clause = StringMembers(
        field="VAR_36c1c67a",
        type="string",
        is_range=False,
        include_unknown=False,
        value=["blood"],
    )
    values: dict[str, ParamValue] = {"ref_samples": FilterValue(filters=[clause])}
    assert _words(values, [samples]) == [
        ValueWords(parameter="Reference samples", value="Sample type: blood")
    ]


def test_each_change_kind_says_its_action_in_display_words() -> None:
    berghei = _words(_BERGHEI, _sheet(_TAXON))
    assert [
        change_words(
            "replace_step", target="Organism", search="Organism", values=berghei
        ),
        change_words("remove_step", target="Organism"),
        change_words("change_value", target="Organism", values=berghei),
    ] == [
        "Replace Organism with Organism (Organism: Plasmodium berghei ANKA)",
        "Drop Organism",
        "Set Organism to Plasmodium berghei ANKA on Organism",
    ]


@pytest.mark.parametrize("kind", sorted(_CHANGE_ROWS))
def test_a_change_row_label_is_the_models_words_and_its_action_is_codes(
    kind: str,
) -> None:
    label = "Require high expression in both male and female gametocytes"
    row = _change(kind, label=label)
    assert (row.label, row.action_words) == (label, _CHANGE_ROWS[kind]["action_words"])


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


def test_a_row_is_a_change_this_thread_applies_never_a_message() -> None:
    with pytest.raises(ValidationError, match="kind"):
        _row(
            kind="other",
            label="Check whether VEuPathDB can run the cross-species query",
            search_name=None,
            operator=None,
        )


def test_a_stored_row_of_a_retired_kind_is_no_row() -> None:
    stored = FollowUpRows.model_validate(
        {
            "rows": [
                {"id": "r1", "label": "Explain the score", "kind": "other"},
                {"id": "r2", "label": FINISH_LABEL, "kind": "finish"},
            ],
            "issued": 2,
        }
    )
    assert ([row.id for row in stored.rows], stored.issued) == (["r2"], 2)


def test_only_a_change_value_row_renames_its_step() -> None:
    with pytest.raises(ValidationError, match="only a change_value row renames"):
        _row(step_name="Blood-stage genes")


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


def test_a_question_names_a_record_as_the_researcher_types_it() -> None:
    question: str = TypeAdapter(Question).validate_python(
        "What is known about the FIKK-family kinase [record:PF3D7_0902100]?"
    )

    assert question == "What is known about the FIKK-family kinase PF3D7_0902100?"


def test_appending_questions_keeps_existing_rows_advances_ids_and_caps_at_four() -> (
    None
):
    existing = FollowUpRows().replaced_by([_row("r1"), _row("r2")])
    appended = existing.appending_questions(["Pull Zanghi 2025", "Check orthologs"])
    assert [(r.id, r.kind, r.label) for r in appended.rows] == [
        ("r1", "add_step", _row("r1").label),
        ("r2", "add_step", _row("r2").label),
        ("r3", "ask", "Pull Zanghi 2025"),
        ("r4", "ask", "Check orthologs"),
    ]
    assert appended.issued == 4

    three = FollowUpRows().replaced_by([_row("r1"), _row("r2"), _row("r3")])
    capped = three.appending_questions(["First", "Second"])
    assert [(r.id, r.label) for r in capped.rows] == [
        ("r1", _row("r1").label),
        ("r2", _row("r2").label),
        ("r3", _row("r3").label),
        ("r4", "First"),
    ]
    assert capped.appending_questions(["Extra"]) == capped
    assert existing.appending_questions([]) == existing
