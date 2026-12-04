from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StepKind, StrategyStep

from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.graph.turn_records import ZeroResultStep
from strategist.ai.lead.case_memory import collect_case_candidates
from strategist.ai.lead.memory_candidates import collect_memory_candidates
from strategist.domain.strategy.build_outcome import BuiltCounts
from strategist.domain.strategy.session import StrategyGraph
from strategist.tests.unit.ai.lead.conftest import pipeline_state


def _graph() -> StrategyGraph:
    graph = StrategyGraph("g1", "kinases", "plasmodb")
    graph.steps = {
        "s1": StrategyStep(
            id="s1",
            kind=StepKind.SEARCH,
            search_name="GenesByGoTerm",
            display_name="GO term kinase",
            parameters={"go_term": StringValue(value="GO:0004672")},
        ),
        "s2": StrategyStep(
            id="s2",
            kind=StepKind.SEARCH,
            search_name="GenesByTextSearch",
            display_name="Text kinase",
            parameters={"text_expression": StringValue(value="kinase")},
        ),
        "s3": StrategyStep(
            id="s3",
            kind=StepKind.COMBINE,
            primary_input_id="s1",
            secondary_input_id="s2",
            operator=CombineOp.INTERSECT,
        ),
    }
    graph.recompute_roots()
    return graph


def _counts(**counts: int) -> BuiltCounts:
    return BuiltCounts(by_step=counts, root_id="s3")


def test_a_checked_strategy_leaves_the_case_it_reached() -> None:
    state = pipeline_state(user_prompt="yes")
    state.domain.record_request_text("Kinases in falciparum")

    [(value, key)] = collect_case_candidates(
        state, graph=_graph(), counts=_counts(s1=40, s2=90, s3=12)
    )

    assert (value.kind, key.startswith("case:")) == ("case", True)
    assert value.content == {
        "case": "outcome",
        "goal": "Kinases in falciparum",
        "site": "plasmodb",
        "structure": "(GO term kinase INTERSECT Text kinase)",
        "root_count": 12,
        "steps": [
            {"search_name": "GenesByGoTerm", "params": {"go_term": "GO:0004672"}},
            {
                "search_name": "GenesByTextSearch",
                "params": {"text_expression": "kinase"},
            },
        ],
    }


def test_a_search_that_once_emptied_and_now_counts_is_a_recovery() -> None:
    state = pipeline_state(
        domain=StrategyDomainState(
            zero_result_history=[
                ZeroResultStep(search_name="GenesByTextSearch", criterion_text="kinase")
            ]
        )
    )

    cases = collect_case_candidates(
        state, graph=_graph(), counts=_counts(s1=40, s2=90, s3=12)
    )

    assert [value.content["case"] for value, _ in cases] == ["outcome", "recovery"]
    assert cases[1][0].content["fixed_params"] == {"text_expression": "kinase"}


def _keys(**counts: int) -> list[str]:
    state = pipeline_state(user_prompt="yes")
    state.domain.record_request_text("Kinases in falciparum")
    return [
        key
        for _, key in collect_case_candidates(
            state, graph=_graph(), counts=_counts(**counts)
        )
    ]


def test_two_turns_on_the_same_case_write_one_key() -> None:
    assert _keys(s1=40, s2=90, s3=12) == _keys(s1=40, s2=90, s3=12)


def test_a_different_count_is_a_different_case() -> None:
    assert _keys(s1=40, s2=90, s3=12) != _keys(s1=40, s2=90, s3=13)


def test_a_search_that_is_still_empty_leaves_no_recovery_case() -> None:
    state = pipeline_state(
        domain=StrategyDomainState(
            zero_result_history=[
                ZeroResultStep(search_name="GenesByTextSearch", criterion_text="kinase")
            ]
        )
    )

    cases = collect_case_candidates(
        state, graph=_graph(), counts=_counts(s1=40, s2=0, s3=0)
    )

    assert [value.content["case"] for value, _ in cases] == ["outcome"]


def test_a_turn_records_each_search_it_emptied_once() -> None:
    domain = StrategyDomainState()

    domain.record_zero_results(_graph(), _counts(s1=0, s2=5, s3=0))
    domain.record_zero_results(_graph(), _counts(s1=0, s2=5, s3=0))

    assert domain.zero_result_history == [
        ZeroResultStep(search_name="GenesByGoTerm", criterion_text="GO term kinase")
    ]


def test_the_strategy_memory_holds_the_steps_the_site_counted() -> None:
    state = pipeline_state(user_prompt="Kinases in falciparum")
    state.turn_markers.strategy_checked = True

    candidates = collect_memory_candidates(
        state, graph=_graph(), counts=_counts(s1=40, s2=90, s3=12)
    )

    strategy = [value for value, _ in candidates if value.kind == "strategy"]
    assert [v.content["root_count"] for v in strategy] == [12]


def test_an_unchecked_turn_offers_only_its_gene_set_notes() -> None:
    state = pipeline_state(user_prompt="Kinases in falciparum")
    state.domain.created_gene_sets = [
        CreatedGeneSet(id="gs1", name="Kinases", gene_count=105)
    ]

    candidates = collect_memory_candidates(
        state, graph=_graph(), counts=_counts(s1=40, s2=90, s3=12)
    )

    assert [key for _, key in candidates] == ["gene_set_note:gs1"]
