from __future__ import annotations

from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)

from strategist.ai.lead.turn_facts import turn_facts
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_REFUSED = "organism takes a value, not the empty value []."


def _session(sync_state: WDKSyncState) -> StrategySession:
    graph = StrategyGraph(graph_id="g1", name="kinases", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="step_and",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=StrategyStepNode(id="step_text", search_name="GenesByText"),
            secondary_input=StrategyStepNode(
                id="step_taxon", search_name="GenesByTaxon"
            ),
        )
    )
    graph.recompute_roots()
    session = StrategySession(site_id="plasmodb")
    session.graph = graph
    session.sync_state = sync_state
    return session


def test_a_step_the_site_does_not_hold_shows_the_reason_and_no_count() -> None:
    session = _session(
        WDKSyncState(
            wdk_step_ids={"step_text": 101, "step_taxon": 102, "step_and": 103},
            step_counts={"step_text": 120, "step_taxon": 5318, "step_and": 40},
            wdk_push_errors={"step_taxon": _REFUSED},
        )
    )

    facts = turn_facts(lead_deps(pipeline_state("plasmodb"), strategy_session=session))

    assert {f.step_id: (f.count, f.error) for f in facts.steps} == {
        "step_text": (120, ""),
        "step_taxon": (None, _REFUSED),
        "step_and": (40, ""),
    }


def test_a_new_step_the_commit_refused_shows_the_reason() -> None:
    session = _session(
        WDKSyncState(
            wdk_step_ids={"step_text": 101},
            step_counts={"step_text": 120},
            wdk_push_errors={"step_taxon": _REFUSED},
        )
    )

    facts = turn_facts(lead_deps(pipeline_state("plasmodb"), strategy_session=session))

    assert {f.step_id: (f.count, f.error) for f in facts.steps} == {
        "step_text": (120, ""),
        "step_taxon": (None, _REFUSED),
        "step_and": (None, ""),
    }
