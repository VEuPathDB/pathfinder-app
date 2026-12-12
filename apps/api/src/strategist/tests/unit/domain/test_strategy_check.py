from __future__ import annotations

from collections.abc import Mapping

from veupathdb.domain.parameters import (
    FilterValue,
    MultiPickValue,
    NumberBounds,
    NumberRange,
    StringValue,
)
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)

from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.strategy_check import (
    AskedValue,
    Mismatch,
    UnavailableCriterion,
    code_checks,
    strategy_lines,
)

_PF = "Plasmodium falciparum 3D7"
_PV = "Plasmodium vivax P01"


def _leaf(step_id: str, search: str, organism: str = _PF) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name=search,
        parameters={"organism": MultiPickValue(values=[organism])},
    )


def _combine(
    step_id: str, left: StrategyStepNode, right: StrategyStepNode, op: CombineOp
) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name=COMBINE_SEARCH_NAME,
        operator=op,
        primary_input=left,
        secondary_input=right,
    )


def _graph(*roots: StrategyStepNode) -> StrategyGraph:
    graph = StrategyGraph(graph_id="g1", name="Check", site_id="plasmodb")
    graph.record_type = "transcript"
    for root in roots:
        graph.steps.update(flatten_tree(root))
    graph.recompute_roots()
    return graph


def _signal_and_tm(op: CombineOp = CombineOp.INTERSECT) -> StrategyGraph:
    return _graph(
        _combine(
            "both",
            _leaf("signal", "GenesWithSignalPeptide"),
            _leaf("tm", "GenesByTransmembraneDomains"),
            op,
        )
    )


_COUNTS: Mapping[str, int | None] = {"signal": 120, "tm": 300, "both": 40}


def _check(
    graph: StrategyGraph | None,
    counts: Mapping[str, int | None] | None = None,
    asked: list[AskedValue] | None = None,
    operators: list[CombineOp] | None = None,
    unavailable: list[UnavailableCriterion] | None = None,
    organism_refusals: list[str] | None = None,
) -> list[Mismatch]:
    return code_checks(
        graph,
        _COUNTS if counts is None else counts,
        asked or [],
        operators or [],
        unavailable or [],
        organism_refusals=organism_refusals or [],
    )


def test_a_thread_with_no_strategy_is_one_mismatch() -> None:
    assert [m.kind for m in _check(None)] == ["no_strategy"]
    assert [m.kind for m in _check(_graph())] == ["no_strategy"]


def test_a_correct_strategy_has_no_mismatch() -> None:
    asked = [
        AskedValue(
            search_name="GenesWithSignalPeptide", parameter="organism", value=[_PF]
        )
    ]
    assert _check(_signal_and_tm(), asked=asked, operators=[CombineOp.INTERSECT]) == []


def test_two_roots_are_a_detached_strategy() -> None:
    graph = _graph(
        _leaf("signal", "GenesWithSignalPeptide"),
        _leaf("tm", "GenesByTransmembraneDomains"),
    )
    assert [m.kind for m in _check(graph)] == ["detached"]


def test_a_step_counting_zero_and_a_step_with_no_count() -> None:
    found = _check(_signal_and_tm(), counts={"signal": 0, "tm": 300})
    assert [(m.kind, m.detail) for m in found] == [
        ("zero", "GenesWithSignalPeptide returns 0."),
        ("no_count", "Combine has no count."),
    ]


def test_an_asked_search_no_step_runs() -> None:
    asked = [
        AskedValue(search_name="GenesByGoTerm", parameter="go_term", value="GO:0016301")
    ]
    assert [m.kind for m in _check(_signal_and_tm(), asked=asked)] == ["missing_search"]


def test_an_asked_value_is_compared_decoded_without_case_or_space() -> None:
    held = [
        AskedValue(
            search_name="GenesWithSignalPeptide",
            parameter="organism",
            value="  plasmodium   FALCIPARUM 3d7 ",
        )
    ]
    other = [
        AskedValue(
            search_name="GenesWithSignalPeptide", parameter="organism", value=_PV
        )
    ]
    assert _check(_signal_and_tm(), asked=held) == []
    assert [m.kind for m in _check(_signal_and_tm(), asked=other)] == ["value"]


def test_a_number_is_held_whatever_its_spelling() -> None:
    graph = _graph(
        StrategyStepNode(
            id="signal",
            search_name="GenesWithSignalPeptide",
            parameters={"min_score": StringValue(value="2.0")},
        )
    )
    asked = [
        AskedValue(search_name="GenesWithSignalPeptide", parameter="min_score", value=2)
    ]
    assert _check(graph, counts={"signal": 5}, asked=asked) == []


def _expression_graph(held: str) -> StrategyGraph:
    return _graph(
        StrategyStepNode(
            id="groups",
            search_name="GroupsByPhyleticPattern",
            parameters={"phyletic_expression": StringValue(value=held)},
        )
    )


def _asked_expression(value: str) -> list[AskedValue]:
    return [
        AskedValue(
            search_name="GroupsByPhyleticPattern",
            parameter="phyletic_expression",
            value=value,
        )
    ]


def test_an_expression_is_held_whatever_parentheses_its_parse_ignores() -> None:
    graph = _expression_graph("(pfal>=1T AND hsap=0T) OR (pviv>=1T AND hsap=0T)")
    asked = _asked_expression("pfal>=1T AND hsap=0T OR pviv>=1T AND hsap=0T")

    assert _check(graph, counts={"groups": 7}, asked=asked) == []


def test_a_regrouped_expression_is_a_value_mismatch() -> None:
    graph = _expression_graph("(pfal>=1T AND hsap=0T) OR pviv>=1T")
    asked = _asked_expression("pfal>=1T AND (hsap=0T OR pviv>=1T)")

    found = _check(graph, counts={"groups": 7}, asked=asked)

    assert [m.kind for m in found] == ["value"]


def test_a_phyletic_species_list_matches_regardless_of_comma_spacing() -> None:
    graph = _graph(
        StrategyStepNode(
            id="orth",
            search_name="GenesByOrthologPattern",
            parameters={"included_species": StringValue(value="pfac, pfad")},
        )
    )
    asked = [
        AskedValue(
            search_name="GenesByOrthologPattern",
            parameter="included_species",
            value="pfac,pfad",
        )
    ]

    assert _check(graph, counts={"orth": 42}, asked=asked) == []


def test_an_asked_operator_no_combine_uses() -> None:
    found = _check(_signal_and_tm(CombineOp.UNION), operators=[CombineOp.INTERSECT])
    assert [m.kind for m in found] == ["operator"]


def test_a_cross_organism_refusal_is_an_organisms_differ_mismatch() -> None:
    refusal = "Cannot INTERSECT steps with different organism scopes."

    found = _check(_signal_and_tm(), organism_refusals=[refusal])

    assert found == [Mismatch(kind="organisms_differ", detail=refusal)]


def test_a_criterion_the_site_lacks_is_reported_and_never_a_missing_search() -> None:
    gpi = UnavailableCriterion(
        criterion="GPI anchor", query="GPI anchor", reason="no_search"
    )
    asked = [
        AskedValue(
            search_name="GenesByGpiAnchor",
            parameter="organism",
            value=[_PF],
            criterion="gpi  ANCHOR",
        )
    ]
    found = _check(_signal_and_tm(), asked=asked, unavailable=[gpi, gpi])
    assert found == [
        Mismatch(
            kind="unavailable_on_site",
            detail=(
                "No search on this site states 'GPI anchor' (looked up as "
                "'GPI anchor'). The reply must say so."
            ),
        )
    ]


def test_each_step_is_one_line_with_decoded_parameters_and_its_count() -> None:
    organism = f'parameters={{"organism": ["{_PF}"]}}'
    assert strategy_lines(_signal_and_tm(), {"signal": 120, "tm": 300}) == [
        (
            "signal: GenesWithSignalPeptide | search=GenesWithSignalPeptide "
            f"| operator=None | inputs=[] | {organism} | count=120 genes"
        ),
        (
            "tm: GenesByTransmembraneDomains | search=GenesByTransmembraneDomains "
            f"| operator=None | inputs=[] | {organism} | count=300 genes"
        ),
        (
            "both: Combine | search=None | operator=INTERSECT | inputs=['signal', 'tm'] "
            "| parameters={} | count=None"
        ),
    ]


def test_filter_parameter_matches_simplified_asked_clause_and_rejects_mismatch() -> (
    None
):
    held_filter = FilterValue(
        filters=[
            NumberRange(
                field="pi_n_pi_s_snpeff",
                type="number",
                is_range=True,
                include_unknown=False,
                value=NumberBounds(max=1.0),
            )
        ]
    )
    graph = _graph(
        StrategyStepNode(
            id="var",
            search_name="GenesByVariantCharacteristics",
            parameters={"gene_variant_stats": held_filter},
        )
    )
    bare_list = [
        AskedValue(
            search_name="GenesByVariantCharacteristics",
            parameter="gene_variant_stats",
            value=[{"field": "pi_n_pi_s_snpeff", "value": {"max": 1}}],
        )
    ]
    wrapped = [
        AskedValue(
            search_name="GenesByVariantCharacteristics",
            parameter="gene_variant_stats",
            value={"filters": [{"field": "pi_n_pi_s_snpeff", "value": {"max": 1}}]},
        )
    ]
    wrong_bound = [
        AskedValue(
            search_name="GenesByVariantCharacteristics",
            parameter="gene_variant_stats",
            value=[{"field": "pi_n_pi_s_snpeff", "value": {"max": 2}}],
        )
    ]
    malformed = [
        AskedValue(
            search_name="GenesByVariantCharacteristics",
            parameter="gene_variant_stats",
            value="not-a-filter-shape",
        )
    ]

    assert _check(graph, counts={"var": 2601}, asked=bare_list) == []
    assert _check(graph, counts={"var": 2601}, asked=wrapped) == []
    assert [m.kind for m in _check(graph, counts={"var": 2601}, asked=wrong_bound)] == [
        "value"
    ]
    assert [m.kind for m in _check(graph, counts={"var": 2601}, asked=malformed)] == [
        "value"
    ]
