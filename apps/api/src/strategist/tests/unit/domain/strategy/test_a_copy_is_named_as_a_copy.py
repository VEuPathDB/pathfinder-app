from veupathdb.domain.strategy import StrategyStepNode

from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.operations import DuplicateStepOp
from strategist.domain.strategy.operations.apply import apply_operation

from ._builders import combine, graph_with, leaf


def test_every_copied_step_is_named_as_a_copy_of_its_source() -> None:
    kinases = StrategyStepNode(
        id="a", search_name="GenesByText", display_name="Kinases"
    )
    graph = graph_with([combine("c", kinases, leaf("b", "GenesWithSignalPeptide"))])

    apply_operation(
        graph,
        DuplicateStepOp(
            source_step_id="c", duplicate_step_id="c_copy", combine_step_id="j"
        ),
    )

    copy = graph.steps["c_copy"]
    assert copy.primary_input_id is not None
    assert copy.secondary_input_id is not None
    assert [
        step_label(graph.steps[step_id])
        for step_id in (
            "c",
            "a",
            "b",
            "c_copy",
            copy.primary_input_id,
            copy.secondary_input_id,
            "j",
        )
    ] == [
        "In both",
        "Kinases",
        "GenesWithSignalPeptide",
        "In both (copy)",
        "Kinases (copy)",
        "GenesWithSignalPeptide (copy)",
        "In both",
    ]
