from __future__ import annotations

from collections.abc import Mapping

from veupathdb.domain.parameters import MultiPickValue, StringValue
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
_MARKS = {
    "GenesWithSignalPeptide": "organism",
    "GenesByTransmembraneDomains": "organism",
    "GenesByOrthologs": "organism",
}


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
) -> list[Mismatch]:
    return code_checks(
        graph,
        _COUNTS if counts is None else counts,
        asked or [],
        operators or [],
        unavailable or [],
        organism_params=_MARKS,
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


def test_an_asked_operator_no_combine_uses() -> None:
    found = _check(_signal_and_tm(CombineOp.UNION), operators=[CombineOp.INTERSECT])
    assert [m.kind for m in found] == ["operator"]


def test_an_intersect_of_two_organisms_with_no_transform_between() -> None:
    graph = _graph(
        _combine(
            "both",
            _leaf("signal", "GenesWithSignalPeptide", _PF),
            _leaf("tm", "GenesByTransmembraneDomains", _PV),
            CombineOp.INTERSECT,
        )
    )
    assert [m.kind for m in _check(graph)] == ["organisms_differ"]


def test_organisms_joined_by_an_ortholog_transform_are_no_mismatch() -> None:
    carried = StrategyStepNode(
        id="carried",
        search_name="GenesByOrthologs",
        parameters={"organism": MultiPickValue(values=[_PF])},
        primary_input=_leaf("tm", "GenesByTransmembraneDomains", _PV),
    )
    graph = _graph(
        _combine(
            "both",
            _leaf("signal", "GenesWithSignalPeptide", _PF),
            carried,
            CombineOp.INTERSECT,
        )
    )
    counts = {"signal": 120, "tm": 300, "carried": 280, "both": 40}
    assert _check(graph, counts=counts) == []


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
            f"| operator=None | inputs=[] | {organism} | count=120"
        ),
        (
            "tm: GenesByTransmembraneDomains | search=GenesByTransmembraneDomains "
            f"| operator=None | inputs=[] | {organism} | count=300"
        ),
        (
            "both: Combine | search=None | operator=INTERSECT | inputs=['signal', 'tm'] "
            "| parameters={} | count=None"
        ),
    ]
