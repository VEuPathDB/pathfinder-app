from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.models.function import FunctionModel
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.exchanges import Exchange
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.strategy_check import Mismatch
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._strategy_judge import Judge, checked

_PF = "Plasmodium falciparum 3D7"
_BUILT = (
    "Find Plasmodium falciparum 3D7 genes with a predicted signal peptide and no "
    "ortholog in any fungal genome."
)
_SWITCHED = (
    "Can you use the SignalP-5.0 prediction instead of 6.0? That is what our lab "
    "used before."
)
_COMPARE = "Compare SignalP-5.0 with SignalP-6.0"
_EXPORT = "export this as a CSV"
_NOT_COMPARED = (
    "The latest request asks to compare SignalP-5.0 with SignalP-6.0, but the "
    "strategy includes only SignalP-5.0 and does not include a SignalP-6.0 result "
    "or comparison."
)


def _signal_peptides() -> StrategySession:
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="Signal", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="both",
            search_name=COMBINE_SEARCH_NAME,
            display_name="Signal peptides without fungal orthologs",
            operator=CombineOp.INTERSECT,
            primary_input=StrategyStepNode(
                id="signal",
                search_name="GenesWithSignalPeptide",
                display_name="Predicted signal peptide in P. falciparum 3D7",
                parameters={
                    "organism": MultiPickValue(values=[_PF]),
                    "signalp_version": SinglePickValue(value="SignalP-5.0"),
                },
            ),
            secondary_input=StrategyStepNode(
                id="fungi",
                search_name="GenesByOrthologPattern",
                display_name="No ortholog in Fungi",
                parameters={
                    "organism": MultiPickValue(values=[_PF]),
                    "excluded_species": SinglePickValue(value="FUNG"),
                },
            ),
        )
    )
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        step_counts={"signal": 649, "fungi": 2632, "both": 498}
    )
    return session


def _asked(judge: Judge, *said: str) -> RunContext[LeadDeps]:
    *before, latest = said
    ctx = lead_run_context(
        site_id="plasmodb",
        user_prompt=latest,
        strategy_session=_signal_peptides(),
    )
    ctx.deps.state.domain.exchanges = [
        Exchange(said=text, reply="Done.") for text in before
    ]
    return replace(ctx, model=FunctionModel(judge.answer))


def _verdict(asks_the_strategy_to_hold_it: bool) -> dict[str, JsonValue]:
    return {
        "matches_the_request": False,
        "mismatches": [
            {
                "kind": "missing_criterion",
                "detail": _NOT_COMPARED,
                "asks_the_strategy_to_hold_it": asks_the_strategy_to_hold_it,
            }
        ],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "said",
    [
        (_BUILT, _SWITCHED, _COMPARE),
        (_BUILT, _SWITCHED, _COMPARE, _EXPORT),
    ],
)
async def test_a_message_that_asks_for_a_comparison_holds_the_strategy_to_nothing(
    said: tuple[str, ...],
) -> None:
    judge = Judge(_verdict(asks_the_strategy_to_hold_it=False))

    found = await checked(_asked(judge, *said), [])

    assert found.mismatches == []
    [prompt] = judge.prompts
    assert prompt.startswith(
        "Researcher's messages, oldest first:\n" + "\n".join(f"- {s}" for s in said)
    )


@pytest.mark.asyncio
async def test_a_criterion_the_strategy_lacks_stays_a_mismatch() -> None:
    judge = Judge(_verdict(asks_the_strategy_to_hold_it=True))

    found = await checked(_asked(judge, _BUILT, _SWITCHED, _COMPARE), [])

    assert found.mismatches == [
        Mismatch(kind="missing_criterion", detail=_NOT_COMPARED)
    ]
