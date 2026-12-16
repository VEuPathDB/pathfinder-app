from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyAst,
    StrategyStepNode,
)

from strategist.domain.root_genes import GeneMoves
from strategist.domain.strategy_change import (
    ChangeKind,
    HeadlineClause,
    StrategyChange,
    strategy_change,
)


def _search(step_id: str, name: str) -> StrategyStepNode:
    return StrategyStepNode(id=step_id, search_name=name, display_name=name)


def _joined() -> StrategyAst:
    return StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="step_join",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=_search("step_sp", "Signal peptide"),
            secondary_input=_search("step_orth", "No ortholog in Fungi"),
        ),
        step_counts={"step_sp": 479, "step_orth": 2632, "step_join": 375},
    )


def _built() -> StrategyChange:
    change = strategy_change(revision_id=1, before=None, after=_joined(), sheets={})
    assert change is not None
    return change


def test_a_first_build_of_several_steps_is_headed_without_a_count() -> None:
    assert _built().headline == (
        HeadlineClause(kind=ChangeKind.ADDED, verb="Built", rest="the strategy"),
    )


def test_the_line_states_its_steps_and_counts() -> None:
    built = _built()
    moved = built.model_copy(update={"count_before": 479})
    pending = built.model_copy(update={"count_after": None})

    assert [
        (
            c.model_dump(by_alias=True)["stepsText"],
            c.model_dump(by_alias=True)["countText"],
        )
        for c in (built, moved, pending)
    ] == [
        ("2 strategy steps", "375"),
        ("2 strategy steps", "479 -> 375"),
        ("2 strategy steps", None),
    ]


def test_each_side_states_the_genes_it_moved() -> None:
    moves = _built().model_copy(
        update={
            "added": GeneMoves(count=1, ids=("PF3D7_0100300",)),
            "dropped": GeneMoves(count=0, ids=()),
        }
    )

    shown = moves.model_dump(by_alias=True)
    assert (shown["addedText"], shown["droppedText"]) == ("+1 gene", "-0 genes")


def test_internal_eda_parameters_never_leak_into_change_rows() -> None:
    eda_step = StrategyStepNode(
        id="step_eda",
        search_name="GenesByEdaSubset_DS_abc",
        display_name="Up in cercariae",
        parameters={
            "eda_dataset_id": StringValue(value="DS_abc"),
            "eda_analysis_spec": StringValue(value='{"studyId":"DS_abc","spec":1}'),
        },
    )
    change = strategy_change(
        revision_id=1,
        before=None,
        after=StrategyAst(record_type="transcript", root=eda_step),
        sheets={},
    )
    assert change is not None
    assert len(change.rows) == 1
    assert change.rows[0].settings == ()
    assert "studyId" not in change.rows[0].line()
    assert "DS_abc" not in change.rows[0].line()
