from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyAst, flatten_tree

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import edit_dispatch, frame_dispatch, pre_turn
from strategist.ai.lead.deltas import EditDelta, FrameResult
from strategist.ai.lead.edit_dispatch import run_edit
from strategist.ai.lead.frame_dispatch import run_frame
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.domain.pending_plan import PendingPlan
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.spec_diff import CriterionChange, SpecDiff
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.sheets import every_sheet_showing
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_RECORDED = json.loads(
    (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "turns"
        / "sibling_strain_turn2_edit.json"
    ).read_text()
)
_RETURN = _RECORDED["editStrategyReturn"]
_DRAFT = _RETURN["summary"]
_REQUEST = _RECORDED["turn2Request"]
_NOTHING = "Nothing was applied: the strategy is unchanged."
_ME49 = "Toxoplasma gondii ME49"
_GT1 = "Toxoplasma gondii GT1"
_CLAIM = "criterion was changed"
_UNFINISHED = "Not applied, the plan is not finished: "


def _leaf(node: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": node["id"],
        "searchName": node["searchName"],
        "parameters": {"organism": {"type": "string", "value": _ME49}},
    }


def _turn_one() -> StrategySession:
    nodes = _RECORDED["turn1Graph"]["nodes"]
    combine, pfam, expression = nodes
    tree = StrategyAst.model_validate(
        {
            "recordType": "transcript",
            "name": "kinases",
            "root": {
                "id": combine["id"],
                "operator": CombineOp.INTERSECT.value,
                "primaryInput": _leaf(pfam),
                "secondaryInput": _leaf(expression),
            },
        }
    )
    session = StrategySession(site_id="toxodb")
    graph = StrategyGraph(graph_id="g1", name="kinases", site_id="toxodb")
    graph.record_type = "transcript"
    graph.steps = flatten_tree(tree.root)
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        step_counts={n["id"]: n["estimatedSize"] for n in nodes}
    )
    return session


def _moved_to_gt1(deps: Any) -> None:
    spec = deps.state.domain.operational_spec
    [pfam] = [c for c in spec.criteria if c.search_name == "GenesByInterproDomain"]
    pfam.resolved_params["organism"] = BoundValue(
        value=StringValue(value=_GT1), source="stated"
    )


async def _the_recorded_edit(
    monkeypatch: pytest.MonkeyPatch, disposition: str = "needs_user"
) -> EditDelta:
    state = pipeline_state("toxodb", user_prompt=_REQUEST, domain=StrategyDomainState())
    intent = UserIntent(
        classification=IntentClassification.EDIT_STRATEGY, inferred_goal=_REQUEST
    )
    deps = lead_deps(state, intent=intent, strategy_session=_turn_one())

    async def _frame(**kwargs: Any) -> FrameResult:
        _moved_to_gt1(kwargs["deps"])
        return FrameResult.model_validate(
            {"disposition": disposition, "reported": _RETURN["reported"]}
        ).decided(kwargs["deps"].state.domain)

    async def _no_marks(*_args: Any) -> dict[str, str]:
        return {}

    monkeypatch.setattr(edit_dispatch, "run_frame", _frame)
    monkeypatch.setattr(
        pre_turn, "sheet_params_for_searches", every_sheet_showing("organism")
    )
    monkeypatch.setattr(pre_turn, "organism_parameters", _no_marks)
    result = await run_edit(deps=deps, parent_tool_call_id="t2", reason=_REQUEST)
    assert isinstance(result, EditDelta)
    return result


def _strings(dumped: object) -> list[str]:
    match dumped:
        case str():
            return [dumped]
        case dict():
            return [s for v in dumped.values() for s in _strings(v)]
        case list():
            return [s for v in dumped for s in _strings(v)]
    return []


async def test_the_recorded_edit_states_nothing_was_applied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delta = await _the_recorded_edit(monkeypatch)

    dumped = delta.model_dump(by_alias=True, mode="json")
    assert dumped["summary"] == _NOTHING
    assert (dumped["operationsApplied"], dumped["pendingStepIds"]) == (
        0,
        ["step_69d06847"],
    )
    assert dumped["pendingPlan"]["rendered"] == (
        "Not applied, waiting on your answer: - [step_69d06847] states "
        f'organism="{_GT1}"; the strategy runs organism="{_ME49}".'
    )
    assert [s for s in _strings(dumped) if _CLAIM in s] == []


async def test_an_edit_pass_that_ends_needing_research_pushes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delta = await _the_recorded_edit(monkeypatch, "needs_research")

    assert (delta.disposition, delta.operations_applied, delta.summary) == (
        "needs_user",
        0,
        _NOTHING,
    )
    assert delta.pending_plan is not None
    assert delta.pending_plan.rendered.startswith(_UNFINISHED)


async def test_a_build_pass_that_ends_needing_research_leaves_a_plan_nothing_builds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _framed(**kwargs: Any) -> FrameResult:
        agent_deps: AgentDeps = kwargs["agent_deps"]
        agent_deps.agent_state.operational_spec_draft.criteria.append(
            Criterion(id="c1", text="kinases", search_name="GenesByInterproDomain")
        )
        return FrameResult(disposition="needs_research")

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _framed)
    deps = lead_deps(pipeline_state("toxodb", user_prompt=_REQUEST))

    result = await run_frame(deps=deps, parent_tool_call_id="t1", work_order="frame")

    assert isinstance(result, FrameResult)
    blocker = deps.state.domain.build_blocker()
    assert (
        result.pending_plan is not None and result.pending_plan.rendered,
        blocker is not None and blocker.render(),
    ) == (
        f"{_UNFINISHED}- [c1] kinases has no step on the strategy yet.",
        "a framing pass that finishes the plan",
    )


async def test_a_needs_user_build_pass_carries_none_of_frames_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _framed(**kwargs: Any) -> FrameResult:
        agent_deps: AgentDeps = kwargs["agent_deps"]
        agent_deps.agent_state.operational_spec_draft.criteria.append(
            Criterion(id="c1", text="kinases", search_name="GenesByInterproDomain")
        )
        return FrameResult(disposition="needs_user")

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _framed)
    deps = lead_deps(pipeline_state("toxodb", user_prompt=_REQUEST))

    result = await run_frame(deps=deps, parent_tool_call_id="t1", work_order="frame")

    assert isinstance(result, FrameResult)
    dumped = result.model_dump(by_alias=True, mode="json")
    assert "summary" not in dumped
    assert [s for s in _strings(dumped) if _CLAIM in s] == []
    assert dumped["pendingPlan"]["rendered"] == (
        "Not applied, waiting on your answer: - [c1] kinases has no step on the "
        "strategy yet."
    )


def test_a_route_is_said_and_frames_text_is_not() -> None:
    result = FrameResult(disposition="needs_user", route="Ask this on ToxoDB.")

    dumped = result.model_dump(by_alias=True, mode="json")
    assert (dumped["route"], dumped["pendingPlan"], _strings(dumped)) == (
        "Ask this on ToxoDB.",
        None,
        ["needs_user", "Ask this on ToxoDB."],
    )


def test_a_pass_with_no_text_carries_no_pending_plan() -> None:
    dumped = FrameResult(disposition="spec_ready").model_dump(by_alias=True)
    assert (dumped["pendingPlan"], dumped["route"]) == (None, "")


@pytest.mark.parametrize("disposition", ["needs_user", "unbound"])
def test_an_edit_that_applied_nothing_cannot_carry_an_applied_operation(
    disposition: str,
) -> None:
    with pytest.raises(ValidationError):
        EditDelta.model_validate(
            {"diff": SpecDiff(), "disposition": disposition, "operationsApplied": 1}
        )


@pytest.mark.parametrize("disposition", ["needs_user", "unbound"])
def test_an_edit_that_applied_nothing_cannot_carry_a_diff(disposition: str) -> None:
    changed = CriterionChange(criterion_id="step_69d06847", disposition="changed")

    with pytest.raises(ValidationError):
        EditDelta.model_validate(
            {"diff": SpecDiff(changes=[changed]), "disposition": disposition}
        )


def test_an_applied_edit_says_nothing_beside_its_diff() -> None:
    assert EditDelta(diff=SpecDiff(), operations_applied=1).summary == ""


def test_an_unbound_edit_states_nothing_was_applied_and_its_refusal() -> None:
    delta = EditDelta(diff=SpecDiff(), disposition="unbound", refusal="no organism")

    assert (delta.summary, delta.refusal) == (_NOTHING, "no organism")


def test_a_dumped_pending_plan_reads_back_whole() -> None:
    plan = PendingPlan(text=_DRAFT, waits_on="build")

    assert PendingPlan.model_validate(plan.model_dump(by_alias=True)) == plan
