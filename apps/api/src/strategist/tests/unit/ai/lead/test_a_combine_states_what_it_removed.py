"""A combine whose result lies within an input states how many of that input's
records it removed, from the counts the site holds."""

from __future__ import annotations

from uuid import uuid4

import pytest
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.turn_facts import turn_facts
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.turn_facts import StepFact
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_SIGNAL = StrategyStepNode(
    id="step_sp",
    search_name="GenesWithSignalPeptide",
    display_name="Predicted Signal Peptide",
)
_ORTHOLOGS = StrategyStepNode(
    id="step_orth",
    search_name="GenesByOrthologPattern",
    display_name="Orthology Phylogenetic Profile",
)


def _join(operator: CombineOp, counts: dict[str, int]) -> StepFact:
    graph = StrategyGraph(graph_id="g1", name="secreted", site_id="toxodb")
    graph.record_type = "transcript"
    joined = StrategyStepNode(
        id="step_join",
        search_name=COMBINE_SEARCH_NAME,
        operator=operator,
        primary_input=_SIGNAL,
        secondary_input=_ORTHOLOGS,
    )
    graph.steps = {
        step_id: step.model_copy(update={"record_class": "transcript"})
        for step_id, step in flatten_tree(joined).items()
    }
    graph.recompute_roots()
    session = StrategySession(site_id="toxodb")
    session.graph = graph
    session.sync_state = WDKSyncState(step_counts=dict(counts))
    state = pipeline_state(
        "toxodb", user_message_id=uuid4(), domain=StrategyDomainState()
    )
    steps = turn_facts(lead_deps(state, strategy_session=session)).steps
    return next(step for step in steps if step.step_id == "step_join")


_COUNTS = {"step_sp": 680, "step_orth": 1240, "step_join": 53}


def test_an_intersect_states_what_it_removed_from_each_input() -> None:
    lines = _join(CombineOp.INTERSECT, _COUNTS).lines()

    assert [line for line in lines if line.startswith("Removed")] == [
        "Removed 627 of the 680 genes in Predicted Signal Peptide",
        "Removed 1,187 of the 1,240 genes in Orthology Phylogenetic Profile",
    ]


@pytest.mark.parametrize(
    ("operator", "named"),
    [
        (CombineOp.MINUS, ["Predicted Signal Peptide"]),
        (CombineOp.RMINUS, ["Orthology Phylogenetic Profile"]),
        (CombineOp.UNION, []),
    ],
)
def test_a_combine_states_only_the_inputs_its_result_lies_within(
    operator: CombineOp, named: list[str]
) -> None:
    join = _join(operator, _COUNTS)

    assert [removal.input_name for removal in join.removals] == named


def test_a_combine_the_site_did_not_count_states_no_removal() -> None:
    counts = {"step_sp": 680, "step_orth": 1240}

    assert _join(CombineOp.INTERSECT, counts).removals == []
