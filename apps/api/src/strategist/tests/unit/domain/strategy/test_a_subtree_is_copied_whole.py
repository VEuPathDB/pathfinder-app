from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import (
    ColocationParams,
    CombineOp,
    StepKind,
    StrategyStepNode,
)

from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.domain.strategy.operations import AddTransformOp, DuplicateStepOp
from strategist.domain.strategy.operations.apply import apply_operation
from strategist.domain.strategy.step_words import StampedKind

from ._builders import combine, graph_with, leaf, transform


def test_a_combine_of_two_searches_is_copied_under_new_ids() -> None:
    graph = graph_with(
        [
            StrategyStepNode(
                id="c",
                search_name="__combine__",
                display_name="Exported kinases",
                operator=CombineOp.COLOCATE,
                colocation_params=ColocationParams(operation="contains"),
                wdk_weight=4,
                primary_input=StrategyStepNode(
                    id="a",
                    search_name="GenesByText",
                    display_name="Kinases",
                    parameters={"text_expression": StringValue(value="kinase")},
                    wdk_weight=2,
                ),
                secondary_input=leaf("b", "GenesWithSignalPeptide"),
            )
        ]
    )
    before = set(graph.steps)

    apply_operation(
        graph,
        DuplicateStepOp(
            source_step_id="c", duplicate_step_id="c_copy", combine_step_id="j"
        ),
    )

    added = set(graph.steps) - before - {"j"}
    copy = graph.steps["c_copy"]
    copied = {copy.primary_input_id, copy.secondary_input_id}
    assert added == {"c_copy", *copied}
    assert len(added) == 3
    assert copied.isdisjoint(before)
    for source_id, copy_id in (
        ("c", "c_copy"),
        ("a", copy.primary_input_id),
        ("b", copy.secondary_input_id),
    ):
        assert copy_id is not None
        source = graph.steps[source_id]
        assert graph.steps[copy_id].model_dump(
            exclude={"id", "primary_input_id", "secondary_input_id", "display_name"}
        ) == source.model_dump(
            exclude={"id", "primary_input_id", "secondary_input_id", "display_name"}
        )
    assert (graph.steps["c"].primary_input_id, graph.steps["c"].secondary_input_id) == (
        "a",
        "b",
    )


def test_a_transform_over_a_search_is_copied_whole() -> None:
    graph = graph_with([transform("t", leaf("a", "GenesByTaxon"))])

    apply_operation(
        graph,
        DuplicateStepOp(
            source_step_id="t", duplicate_step_id="t_copy", combine_step_id="j"
        ),
    )

    copy = graph.steps["t_copy"]
    assert (copy.kind, copy.search_name) == (StepKind.TRANSFORM, "orthologs")
    assert copy.primary_input_id not in {None, "a"}
    assert copy.primary_input_id is not None
    copied_leaf = graph.steps[copy.primary_input_id]
    assert (copied_leaf.kind, copied_leaf.search_name) == (
        StepKind.SEARCH,
        "GenesByTaxon",
    )
    assert len(graph.steps) == 5


def test_the_copy_of_a_combine_carries_a_round_trip_beside_its_source() -> None:
    graph = graph_with([combine("c", leaf("a"), leaf("b"))])

    for op in (
        DuplicateStepOp(
            source_step_id="c", duplicate_step_id="c_copy", combine_step_id="j"
        ),
        AddTransformOp(
            step=transform("to_y", leaf("unused")),
            input_id="c_copy",
            mode="before-consumer",
        ),
        AddTransformOp(
            step=transform("back", leaf("unused")),
            input_id="to_y",
            mode="before-consumer",
        ),
    ):
        apply_operation(graph, op)

    ast = graph.to_strategy_ast()
    assert ast is not None
    assert ast.root.id == "j"
    assert ast.root.operator is CombineOp.INTERSECT
    assert ast.root.primary_input is not None
    assert ast.root.primary_input.id == "c"
    back = ast.root.secondary_input
    assert back is not None
    assert back.id == "back"
    assert back.primary_input is not None
    assert back.primary_input.id == "to_y"
    assert back.primary_input.primary_input is not None
    assert back.primary_input.primary_input.id == "c_copy"
    assert len(graph.steps) == 9


def test_every_copied_step_keeps_its_analysis_kind() -> None:
    graph = graph_with([combine("c", leaf("a", "EdaSearch"), leaf("b"))])
    stamped = StampedKind(search_name="EdaSearch", kind=AnalysisKind.COMPUTE)
    graph.note_analysis_kinds({"a": stamped})

    apply_operation(
        graph,
        DuplicateStepOp(
            source_step_id="c", duplicate_step_id="c_copy", combine_step_id="j"
        ),
    )

    copied_leaf = graph.steps["c_copy"].primary_input_id
    assert copied_leaf is not None
    assert graph.words.analysis_kinds == {"a": stamped, copied_leaf: stamped}
