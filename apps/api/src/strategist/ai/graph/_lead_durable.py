"""The durable calls one Lead response parks, and how their answers divide.

A response can defer a sub-agent dispatch and calls of the Lead's own together.
One park carries both groups; the sub-agent's group is named by the calls it
suspended on, and the rest belong to the Lead's own run.
"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from assistant_core.conversation.vercel_adapter import DeferredToolHint
from assistant_core.graph import approvals
from assistant_core.graph.durable import durable_tool_results
from assistant_core.graph.turn_state import (
    DurableCall,
    DurableDeferral,
    DurableTaskResult,
    PendingDurableCall,
    SubAgentApprovalPending,
)
from pydantic import JsonValue
from pydantic_ai.messages import ModelMessage, ToolReturn
from pydantic_ai.tools import DeferredToolRequests, DeferredToolResults

from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import ControlTestRun, TurnMarkers
from strategist.ai.lead.sub_agent_tools import WIRE_PHASE_BY_ROLE, LeadDeps
from strategist.ai.tools.standalone.eda_statistics import EDA_PCA, pca_statistic
from strategist.ai.tools.standalone.experiment import CONTROL_TESTS, control_test_run
from strategist.ai.tools.standalone.optimization import (
    PARAMETER_SWEEP,
    sweep_control_runs,
)
from strategist.ai.tools.standalone.separation import SEPARATION, separation_chunks
from strategist.domain.separation import SeparationReport
from strategist.domain.separation_brief import brief_of
from strategist.domain.statistic_facts import StatisticFact

__all__ = [
    "ConcurrentDurableDispatchError",
    "answered_durable_results",
    "control_results_answered",
    "durable_resume_hints",
    "inner_durable_calls",
    "outer_durable_calls",
    "pending_durable_call",
    "separations_answered",
    "split_durable_answers",
    "statistics_answered",
    "with_briefs",
    "with_reports",
]


def control_results_answered(
    parked: PendingDurableCall,
    answers: Mapping[UUID, DurableTaskResult],
) -> list[ControlTestRun]:
    """Every control result a finished control test or sweep filed."""
    runs: list[ControlTestRun] = []
    for call in parked.durable_calls:
        answer = answers[call.task_id]
        if answer.status != "success":
            continue
        if call.durable_tool_name == CONTROL_TESTS.tool_name:
            run = control_test_run(answer.result, tool_call_id=call.tool_call_id)
            runs.extend([] if run is None else [run])
        elif call.durable_tool_name == PARAMETER_SWEEP.tool_name:
            runs.extend(
                sweep_control_runs(answer.result, tool_call_id=call.tool_call_id)
            )
    return runs


def statistics_answered(
    parked: PendingDurableCall,
    answers: Mapping[UUID, DurableTaskResult],
) -> list[StatisticFact]:
    """Every statistic a finished reduction computed."""
    return [
        pca_statistic(answers[call.task_id].result)
        for call in parked.durable_calls
        if call.durable_tool_name == EDA_PCA.tool_name
        and answers[call.task_id].status == "success"
    ]


def separations_answered(
    parked: PendingDurableCall,
    answers: Mapping[UUID, DurableTaskResult],
    markers: TurnMarkers,
) -> dict[UUID, SeparationReport]:
    """Each finished separation's report, its references held to this message's reads.

    A reference no read of the message returned leaves the report; the counts
    it was measured with stay.
    """
    return {
        call.task_id: SeparationReport.model_validate(
            answers[call.task_id].result
        ).with_references_read(markers.retrieved_as)
        for call in parked.durable_calls
        if call.durable_tool_name == SEPARATION.tool_name
        and answers[call.task_id].status == "success"
    }


def with_reports(
    answers: Mapping[UUID, DurableTaskResult],
    reports: Mapping[UUID, SeparationReport],
) -> dict[UUID, DurableTaskResult]:
    """The answers, each separation's carrying its checked report."""
    return {
        task_id: answer
        if task_id not in reports
        else answer.model_copy(
            update={"result": reports[task_id].model_dump(by_alias=True, mode="json")}
        )
        for task_id, answer in answers.items()
    }


def with_briefs(
    parked: PendingDurableCall,
    answered: DeferredToolResults,
    reports: Mapping[UUID, SeparationReport],
) -> DeferredToolResults:
    """The answers, each separation's returning its brief to the model.

    The chunks keep the whole report, so the card still lists every control.
    """
    calls = dict(answered.calls)
    for call in parked.durable_calls:
        report = reports.get(call.task_id)
        if report is None:
            continue
        calls[call.tool_call_id] = ToolReturn(
            return_value={
                "status": "success",
                "result": brief_of(report).model_dump(by_alias=True, mode="json"),
            },
            metadata=separation_chunks(report, call.tool_call_id),
        )
    return DeferredToolResults(calls=calls, approvals=answered.approvals)


def answered_durable_results(
    parked: PendingDurableCall, state: PipelineState
) -> DeferredToolResults:
    reports = separations_answered(parked, state.durable_answers, state.turn_markers)
    state.domain.separation_offers.update(
        {str(task): r.offer for task, r in reports.items() if r.offer is not None}
    )
    answers = with_reports(state.durable_answers, reports)
    state.turn_markers.record_control_tests(control_results_answered(parked, answers))
    state.domain.record_statistics(statistics_answered(parked, answers))
    return with_briefs(parked, durable_tool_results(parked, answers), reports)


class ConcurrentDurableDispatchError(RuntimeError):
    """Two sub-agent dispatches in one Lead response both parked durable calls."""

    def __init__(self, tool_call_ids: list[str]) -> None:
        super().__init__(
            "Two sub-agent dispatches deferred durable calls in one response "
            f"({', '.join(tool_call_ids)}). One suspended run is checkpointed "
            "per turn, so the second would be re-run rather than resumed.",
        )


def _durable_call(
    *,
    tool_call_id: str,
    tool_name: str,
    args: dict[str, JsonValue],
    deferral: DurableDeferral,
) -> DurableCall:
    return DurableCall(
        tool_call_id=tool_call_id,
        tool_name=tool_name,
        args=args,
        task_id=deferral.task_id,
        durable_tool_name=deferral.tool_name,
    )


def inner_durable_calls(
    pending: SubAgentApprovalPending,
    deferrals: dict[str, DurableDeferral],
) -> list[DurableCall]:
    """The calls a sub-agent parked, each bound to the task that answers it."""
    return [
        _durable_call(
            tool_call_id=inner.tool_call_id,
            tool_name=inner.tool_name,
            args=inner.args,
            deferral=deferrals[inner.tool_call_id],
        )
        for inner in pending.approvals
    ]


def outer_durable_calls(parked: PendingDurableCall) -> list[DurableCall]:
    """The parked calls the Lead made itself, which its own run answers."""
    sub_agent = parked.sub_agent
    if sub_agent is None:
        return list(parked.durable_calls)
    inner = {call.tool_call_id for call in sub_agent.approvals}
    return [call for call in parked.durable_calls if call.tool_call_id not in inner]


def split_durable_answers(
    parked: PendingDurableCall,
    answered: DeferredToolResults,
) -> tuple[DeferredToolResults, DeferredToolResults]:
    """The answers the sub-agent resumes with, and the ones the Lead does."""
    own = {call.tool_call_id for call in outer_durable_calls(parked)}
    return (
        DeferredToolResults(
            calls={k: v for k, v in answered.calls.items() if k not in own},
        ),
        DeferredToolResults(
            calls={k: v for k, v in answered.calls.items() if k in own},
        ),
    )


def durable_resume_hints(parked: PendingDurableCall) -> list[DeferredToolHint]:
    """What the resumed stream re-announces for this park.

    A sub-agent's inner calls are rendered by the dispatch that ran them, so
    the dispatch stands for them; every other call is announced by itself.
    """
    hints = [
        DeferredToolHint(
            tool_call_id=call.tool_call_id,
            tool_name=call.tool_name,
            tool_args=dict(call.args),
        )
        for call in outer_durable_calls(parked)
    ]
    if parked.sub_agent is None:
        return hints
    return [approvals.deferred_hint(parked), *hints]


def pending_durable_call(
    *,
    output: DeferredToolRequests,
    deps: LeadDeps,
    messages: list[ModelMessage],
) -> PendingDurableCall | None:
    """The durable calls a deferred Lead run waits on the worker for.

    They outrank an approval in the same response: their tasks are already
    running, and an unapproved Lead tool is re-collected by pydantic-ai on the
    next run. One suspended run is checkpointed per turn, so two dispatches
    cannot be parked together.
    """
    dispatches = [
        call
        for call in output.calls
        if call.tool_call_id in deps.pending_sub_agent_durables
    ]
    if len(dispatches) > 1:
        raise ConcurrentDurableDispatchError([c.tool_call_id for c in dispatches])
    own_parts = [
        call for call in output.calls if call.tool_call_id in deps.durable_deferrals
    ]
    own = [
        _durable_call(
            tool_call_id=call.tool_call_id,
            tool_name=call.tool_name,
            args=call.args_as_dict(),
            deferral=deps.durable_deferrals[call.tool_call_id],
        )
        for call in own_parts
    ]
    if dispatches:
        park = deps.pending_sub_agent_durables[dispatches[0].tool_call_id]
        return approvals.parked_durable_call(
            call=dispatches[0],
            phase=WIRE_PHASE_BY_ROLE[park.pending.role],
            messages=messages,
            durable_calls=inner_durable_calls(park.pending, park.deferrals) + own,
            sub_agent=park.pending,
        )
    if not own:
        return None
    return approvals.parked_durable_call(
        call=own_parts[0],
        phase="lead",
        messages=messages,
        durable_calls=own,
    )
