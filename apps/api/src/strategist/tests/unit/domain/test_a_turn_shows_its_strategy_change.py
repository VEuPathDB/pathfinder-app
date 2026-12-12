from __future__ import annotations

from veupathdb.domain.parameters import (
    FilterFacet,
    FilterValue,
    InputDatasetValue,
    MultiPickValue,
    NumberBounds,
    NumberRange,
    NumberValue,
    SinglePickValue,
    StringValue,
    VocabOption,
)
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyAst,
    StrategyStepNode,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.root_genes import GeneMoves
from strategist.domain.strategy.ast_diff import StepMark
from strategist.domain.strategy_change import (
    ChangeKind,
    ChangeRow,
    HeadlineClause,
    SettingMove,
    Sheets,
    StrategyChange,
    VersionStep,
    searches_to_label,
    strategy_change,
)

_SIGNAL = "Signal peptide"
_FOLD = "Gametocyte fold change"
_FOLD_SEARCH = "GenesByRNASeqFoldChange"


def _info(name: str, display: str, *, visible: bool = True) -> ParameterInfo:
    return ParameterInfo(
        name=name,
        display_name=display,
        type="string",
        required=True,
        is_visible=visible,
        site_set=False,
        help="",
    )


_SHEETS: Sheets = {
    _FOLD_SEARCH: [
        _info("fold_change", "Fold change >="),
        ParameterInfo(
            name="direction",
            display_name="Direction",
            type="single-pick-vocabulary",
            required=True,
            is_visible=True,
            site_set=False,
            help="",
            allowed_values=[
                VocabOption(value="up", display="up-regulated"),
                VocabOption(value="down", display="down-regulated"),
            ],
        ),
        _info("dataset_url", "Dataset", visible=False),
    ]
}


def _signal() -> StrategyStepNode:
    return StrategyStepNode(
        id="step_sp", search_name="GenesWithSignalPeptide", display_name=_SIGNAL
    )


def _fold(fold: float = 4, direction: str = "up") -> StrategyStepNode:
    return StrategyStepNode(
        id="step_fold",
        search_name=_FOLD_SEARCH,
        parameters={
            "direction": SinglePickValue(value=direction),
            "fold_change": NumberValue(value=fold),
            "dataset_url": StringValue(value="https://example.org/ds"),
        },
        display_name=_FOLD,
    )


def _alone() -> StrategyAst:
    return StrategyAst(
        record_type="transcript", root=_signal(), step_counts={"step_sp": 479}
    )


def _joined(
    fold: StrategyStepNode | None = None,
    operator: CombineOp = CombineOp.INTERSECT,
    root_count: int = 61,
) -> StrategyAst:
    return StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="step_join",
            search_name=COMBINE_SEARCH_NAME,
            operator=operator,
            primary_input=_signal(),
            secondary_input=fold or _fold(),
        ),
        step_counts={"step_sp": 479, "step_fold": 1206, "step_join": root_count},
    )


def _change(before: StrategyAst | None, after: StrategyAst | None) -> StrategyChange:
    change = strategy_change(revision_id=7, before=before, after=after, sheets=_SHEETS)
    assert change is not None
    return change


def test_a_first_build_starts_with_its_searches() -> None:
    change = _change(None, _alone())

    assert change.rows == (ChangeRow(kind=ChangeKind.ADDED, step=_SIGNAL),)
    assert change.headline == (
        HeadlineClause(kind=ChangeKind.ADDED, verb="Started with", rest=_SIGNAL),
    )
    assert (change.count_before, change.count_after) == (None, 479)
    assert [(s.id, s.mark, s.estimated_size) for s in change.steps] == [
        ("step_sp", StepMark.ADDED, 479)
    ]


def test_an_added_search_lists_its_values_in_the_site_s_words() -> None:
    change = _change(_alone(), _joined())

    assert [row.line() for row in change.rows] == [
        f"{_FOLD} (Fold change >= 4, Direction: up-regulated)"
    ]
    assert change.headline == (
        HeadlineClause(kind=ChangeKind.ADDED, verb="Added", rest=_FOLD),
    )
    assert {s.id: s.mark for s in change.steps} == {
        "step_join": StepMark.ADDED,
        "step_sp": StepMark.KEPT,
        "step_fold": StepMark.ADDED,
    }
    assert (
        change.count_before,
        change.count_after,
        change.root_step_id,
        change.step_count,
    ) == (479, 61, "step_join", 2)


def test_a_changed_step_lists_every_parameter_it_moved() -> None:
    change = _change(_joined(), _joined(_fold(8, "down"), root_count=23))

    assert change.rows == (
        ChangeRow(
            kind=ChangeKind.CHANGED,
            step=_FOLD,
            settings=(
                SettingMove(name="Fold change >=", before="4", after="8"),
                SettingMove(
                    name="Direction", before="up-regulated", after="down-regulated"
                ),
            ),
        ),
    )
    assert change.headline == (
        HeadlineClause(
            kind=ChangeKind.CHANGED,
            verb="Changed",
            rest=f"{_FOLD}: Fold change >= 4 -> 8, Direction: up-regulated -> "
            "down-regulated",
        ),
    )
    fold = next(s for s in change.steps if s.id == "step_fold")
    assert fold.mark is StepMark.CHANGED


def test_a_changed_row_shows_only_the_parameters_an_added_row_shows() -> None:
    sheets: Sheets = {
        _FOLD_SEARCH: [
            *_SHEETS[_FOLD_SEARCH],
            _info("organism", "Organism").model_copy(update={"site_set": True}),
        ]
    }

    def fold(cutoff: float, dataset: str, organism: str) -> StrategyStepNode:
        return _fold(cutoff).model_copy(
            update={
                "parameters": {
                    "fold_change": NumberValue(value=cutoff),
                    "dataset_url": StringValue(value=dataset),
                    "organism": StringValue(value=organism),
                }
            }
        )

    before = _joined(fold(4, "https://example.org/a", "Plasmodium falciparum 3D7"))
    after = _joined(fold(8, "https://example.org/b", "Plasmodium vivax P01"))
    changed = strategy_change(revision_id=7, before=before, after=after, sheets=sheets)
    added = strategy_change(revision_id=7, before=_alone(), after=after, sheets=sheets)

    assert changed is not None
    assert added is not None
    assert [row.line() for row in (*added.rows, *changed.rows)] == [
        f"{_FOLD} (Fold change >= 8)",
        f"{_FOLD}: Fold change >= 4 -> 8",
    ]


def test_a_changed_operator_names_both_operations() -> None:
    change = _change(_joined(), _joined(operator=CombineOp.UNION, root_count=1500))

    assert [row.line() for row in change.rows] == ["Combine: In both -> In either"]
    join = next(s for s in change.steps if s.id == "step_join")
    assert (join.mark, join.display_name) == (StepMark.CHANGED, "In either")


def test_a_removed_search_is_named_and_the_tree_drops_it() -> None:
    change = _change(_joined(), _alone())

    assert [(row.verb_word(), row.line()) for row in change.rows] == [
        ("Removed", _FOLD)
    ]
    assert [s.id for s in change.steps] == ["step_sp"]


def test_a_mix_of_kinds_is_summed_up_by_kind() -> None:
    before = StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="step_join",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=_fold(),
            secondary_input=StrategyStepNode(
                id="step_tm", search_name="GenesByTransmembrane", display_name="TM"
            ),
        ),
    )
    after = _joined(_fold(8))

    change = _change(before, after)

    assert [(row.verb_word(), row.line()) for row in change.rows] == [
        ("Added", _SIGNAL),
        ("Changed", f"{_FOLD}: Fold change >= 4 -> 8"),
        ("Removed", "TM"),
    ]
    assert change.headline == (
        HeadlineClause(kind=ChangeKind.ADDED, verb="Added", rest="1 step"),
        HeadlineClause(kind=ChangeKind.CHANGED, verb="changed", rest="1"),
        HeadlineClause(kind=ChangeKind.REMOVED, verb="removed", rest="1"),
    )


def test_a_value_with_no_sheet_reads_by_its_parameter_name() -> None:
    change = strategy_change(
        revision_id=7, before=_joined(), after=_joined(_fold(8)), sheets={}
    )

    assert change is not None
    assert [row.line() for row in change.rows] == [f"{_FOLD}: fold_change: 4 -> 8"]


def test_a_private_value_is_never_named() -> None:
    def upload(dataset: str) -> StrategyAst:
        return StrategyAst(
            record_type="transcript",
            root=StrategyStepNode(
                id="step_list",
                search_name="GeneByLocusTag",
                parameters={"ds_gene_ids": InputDatasetValue(dataset_id=dataset)},
                display_name="My gene list",
            ),
        )

    change = _change(upload("1111"), upload("2222"))

    assert [row.line() for row in change.rows] == ["My gene list: ds_gene_ids"]
    assert "1111" not in change.model_dump_json()
    assert "2222" not in change.model_dump_json()


def test_a_cleared_strategy_removes_every_search() -> None:
    change = _change(_joined(), None)

    assert [row.line() for row in change.rows] == [_SIGNAL, _FOLD]
    assert change.headline == (
        HeadlineClause(kind=ChangeKind.REMOVED, verb="Removed", rest="2 steps"),
    )
    assert (change.steps, change.root_step_id, change.count_after) == ((), None, None)


def test_a_turn_that_changed_nothing_shows_no_change() -> None:
    recounted = _joined(root_count=60)

    assert [
        strategy_change(revision_id=7, before=_joined(), after=recounted, sheets={}),
        strategy_change(revision_id=7, before=None, after=None, sheets={}),
    ] == [None, None]


def test_only_added_and_changed_searches_need_their_sheets() -> None:
    assert searches_to_label(_alone(), _joined()) == {_FOLD_SEARCH}
    assert searches_to_label(_joined(), _alone()) == set()


def _leaf(n: int) -> StrategyStepNode:
    return StrategyStepNode(
        id=f"s{n}",
        search_name=f"GenesBy{n}",
        parameters={"cutoff": NumberValue(value=n)},
        display_name=f"Search {n}",
    )


def _combine(
    step_id: str, left: StrategyStepNode, right: StrategyStepNode
) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input=left,
        secondary_input=right,
    )


def _nested(deep_cutoff: float) -> StrategyAst:
    deep = _leaf(5).model_copy(
        update={"parameters": {"cutoff": NumberValue(value=deep_cutoff)}}
    )
    inner = _combine("c3", _combine("c4", _leaf(4), deep), _leaf(6))
    return StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="t1",
            search_name="GenesByOrthologs",
            display_name="Orthologs",
            primary_input=_combine(
                "c1",
                _combine("c2", _leaf(1), _leaf(2)),
                _combine("c5", inner, _leaf(3)),
            ),
        ),
    )


def test_a_deep_change_in_a_nested_tree_marks_only_that_step() -> None:
    change = _change(_nested(5), _nested(9))

    assert (len(change.steps), change.step_count) == (12, 7)
    assert [s.id for s in change.steps if s.mark is not StepMark.KEPT] == ["s5"]
    assert [row.line() for row in change.rows] == ["Search 5: cutoff: 5 -> 9"]
    c4 = next(s for s in change.steps if s.id == "c4")
    assert (c4.primary_input_step_id, c4.secondary_input_step_id) == ("s4", "s5")


def test_added_rows_render_filter_bounds_summarize_strains_and_omit_na() -> None:
    strains = [f"Plasmodium falciparum Strain{i}" for i in range(6)]
    sheets: Sheets = {
        "GenesByTest": [
            ParameterInfo(
                name="stats",
                display_name="Variant Characteristics",
                type="filter",
                required=True,
                is_visible=True,
                site_set=False,
                help="",
                filter_fields=[
                    FilterFacet(
                        term="pi_n_pi_s",
                        display="piN/piS",
                        parent=None,
                        type="number",
                        is_range=True,
                        units=None,
                        precision=1,
                        members=[],
                    )
                ],
            ),
            _info("included", "Included Species"),
            _info("excluded", "Excluded Species"),
        ]
    }
    after = StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="s1",
            search_name="GenesByTest",
            display_name="Conserved",
            parameters={
                "stats": FilterValue(
                    filters=[
                        NumberRange(
                            field="pi_n_pi_s",
                            type="number",
                            is_range=True,
                            include_unknown=False,
                            value=NumberBounds(min=None, max=1.0),
                        )
                    ]
                ),
                "included": MultiPickValue(values=strains),
                "excluded": StringValue(value="n/a"),
            },
        ),
        step_counts={"s1": 119},
    )

    change = strategy_change(
        revision_id=1,
        before=None,
        after=after,
        sheets=sheets,
        moved=(
            GeneMoves(count=1, ids=("PF3D7_0100100",)),
            GeneMoves(count=0, ids=()),
        ),
    )

    assert change is not None
    assert change.dropped is None
    assert change.model_dump(by_alias=True)["droppedText"] is None
    assert [row.line() for row in change.rows] == [
        (
            "Conserved (Variant Characteristics: piN/piS: at most 1, "
            "Included Species: 6 Plasmodium falciparum strains)"
        )
    ]
    assert set(change.steps[0].parameters) == {"stats", "included", "excluded"}
    legacy = VersionStep.model_validate(
        {
            "id": "s1",
            "displayName": "Legacy step",
            "searchName": "GenesByTaxon",
            "kind": "search",
            "mark": "kept",
        }
    )
    assert legacy.parameters == {}
