"""An edit pass that ends in a question pushes nothing: its delta carries no
diff, names the criteria the plan moved as pending, and keeps what the pass
reported about a requirement."""

from __future__ import annotations

from typing import Any, Literal

import pytest
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyAst, flatten_tree

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import edit_dispatch, pre_turn
from strategist.ai.lead.deltas import EditDelta, FrameResult, PassGap
from strategist.ai.lead.edit_dispatch import run_edit
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.requirement_reports import (
    ReportedRequirement,
    RequirementProblem,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.sheets import every_sheet_showing
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_SWAP = "Switch the organism on the signal peptide step to P01."


def _leaf(step_id: str, search_name: str) -> dict[str, Any]:
    return {
        "id": step_id,
        "searchName": search_name,
        "parameters": {"organism": {"type": "string", "value": "3D7"}},
    }


def _session() -> StrategySession:
    tree = StrategyAst.model_validate(
        {
            "recordType": "transcript",
            "name": "secreted",
            "root": {
                "id": "root",
                "operator": CombineOp.INTERSECT.value,
                "primaryInput": _leaf("signal", "GenesBySignalPeptide"),
                "secondaryInput": _leaf("tm", "GenesByTransmembraneDomains"),
            },
        }
    )
    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph(graph_id="g1", name="secreted", site_id="plasmodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(tree.root)
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(step_counts={"root": 288})
    return session


_REPORTED = ReportedRequirement(
    requirement="a 4-fold cutoff",
    problem=RequirementProblem.NEEDS_THE_ANALYSIS_WORKFLOW,
)


_GAP = PassGap(
    kind="question_without_readings",
    sentence="'Which cutoff?' reaches the card with no readings.",
)


async def _edit_that_stops_on_a_question(
    monkeypatch: pytest.MonkeyPatch,
    disposition: Literal["spec_ready", "needs_user"] = "needs_user",
) -> EditDelta:
    state = pipeline_state(user_prompt=_SWAP, domain=StrategyDomainState())
    intent = UserIntent(
        classification=IntentClassification.EDIT_STRATEGY, inferred_goal=_SWAP
    )
    deps: LeadDeps = lead_deps(state, intent=intent, strategy_session=_session())

    async def _frame(**kwargs: Any) -> FrameResult:
        spec = kwargs["deps"].state.domain.operational_spec
        [signal] = [c for c in spec.criteria if c.id == "signal"]
        signal.resolved_params["organism"] = BoundValue(
            value=StringValue(value="P01"), source="chosen"
        )
        kwargs["deps"].state.domain.record_the_pass_questions(
            [OpenQuestion(question="Which cutoff?", criterion_id="tm")]
        )
        return FrameResult(
            disposition=disposition, reported=[_REPORTED], gaps=[_GAP]
        ).decided(kwargs["deps"].state.domain)

    async def _no_marks(*_args: Any) -> dict[str, str]:
        return {}

    monkeypatch.setattr(edit_dispatch, "run_frame", _frame)
    monkeypatch.setattr(
        pre_turn, "sheet_params_for_searches", every_sheet_showing("organism")
    )
    monkeypatch.setattr(pre_turn, "organism_parameters", _no_marks)
    result = await run_edit(deps=deps, parent_tool_call_id="t1", reason=_SWAP)
    assert isinstance(result, EditDelta)
    return result


async def test_the_delta_names_the_moved_criterion_as_pending_and_carries_no_diff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delta = await _edit_that_stops_on_a_question(monkeypatch)

    assert (delta.disposition, delta.diff.changes, delta.pending_step_ids) == (
        "needs_user",
        [],
        ["signal"],
    )
    assert delta.operations_applied == 0


@pytest.mark.asyncio
async def test_the_delta_carries_what_the_pass_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delta = await _edit_that_stops_on_a_question(monkeypatch)

    assert delta.reported == [_REPORTED]


async def test_the_delta_carries_the_gaps_the_pass_degraded_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delta = await _edit_that_stops_on_a_question(monkeypatch)

    assert delta.gaps == [_GAP]


async def test_a_ready_pass_whose_card_binds_a_value_pushes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delta = await _edit_that_stops_on_a_question(monkeypatch, "spec_ready")

    plan = delta.pending_plan
    assert (delta.disposition, delta.operations_applied) == ("needs_user", 0)
    assert (None if plan is None else plan.rendered) == (
        'Not applied, waiting on your answer: - [signal] states organism="P01"; '
        'the strategy runs organism="3D7".'
    )
