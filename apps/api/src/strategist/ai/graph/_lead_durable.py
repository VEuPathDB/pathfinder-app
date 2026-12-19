"""The durable calls one agent response parks, and what their answers record."""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from assistant_core.graph import approvals
from assistant_core.graph.durable import durable_tool_results
from assistant_core.graph.turn_state import (
    DurableCall,
    DurableDeferral,
    DurableTaskResult,
    PendingDurableCall,
)
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, JsonValue
from pydantic_ai.messages import ModelMessage, ToolReturn
from pydantic_ai.tools import DeferredToolRequests, DeferredToolResults

from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import ControlTestRun, TurnMarkers
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.eda_compute import EDA_COMPUTE
from strategist.ai.tools.standalone.eda_statistics import EDA_PCA, pca_statistic
from strategist.ai.tools.standalone.enrichment import ENRICHMENT
from strategist.ai.tools.standalone.experiment import CONTROL_TESTS, control_test_run
from strategist.ai.tools.standalone.optimization import (
    PARAMETER_SWEEP,
    sweep_control_runs,
)
from strategist.ai.tools.standalone.separation import SEPARATION, separation_chunks
from strategist.domain.eda_parts import EdaComputeSummary
from strategist.domain.separation import SeparationReport
from strategist.domain.separation_brief import brief_of
from strategist.domain.statistic_facts import StatisticFact
from strategist.services.enrichment import StepEnrichment

__all__ = [
    "control_results_answered",
    "enrichments_answered",
    "pending_durable_call",
    "record_durable_answers",
    "separations_answered",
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


def enrichments_answered(
    parked: PendingDurableCall,
    answers: Mapping[UUID, DurableTaskResult],
) -> list[StepEnrichment]:
    return [
        StepEnrichment.model_validate(answers[call.task_id].result)
        for call in parked.durable_calls
        if call.durable_tool_name == ENRICHMENT.tool_name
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


class _ComputeSummaryEnvelope(CamelModel):
    """The compute summary a finished DE job carries, when present."""

    model_config = ConfigDict(extra="ignore")

    compute: EdaComputeSummary | None = None


def record_eda_comparison(
    parked: PendingDurableCall,
    answers: Mapping[UUID, DurableTaskResult],
    state: PipelineState,
) -> None:
    """Keep the open analysis facts in sync with a completed DE worker run."""
    current = state.domain.eda_analysis
    if current is None:
        return
    for call in parked.durable_calls:
        if call.durable_tool_name != EDA_COMPUTE.tool_name:
            continue
        answer = answers[call.task_id]
        if answer.status != "success":
            continue
        parsed = _ComputeSummaryEnvelope.model_validate(answer.result)
        if parsed.compute is None:
            continue
        current = current.model_copy(
            update={
                "compute": parsed.compute,
                "num_computations": max(1, current.num_computations),
            }
        )
    state.domain.eda_analysis = current


def record_durable_answers(
    parked: PendingDurableCall, state: PipelineState
) -> DeferredToolResults:
    reports = separations_answered(parked, state.durable_answers, state.turn_markers)
    state.domain.separation_offers.update(
        {str(task): r.offer for task, r in reports.items() if r.offer is not None}
    )
    answers = with_reports(state.durable_answers, reports)
    state.turn_markers.record_control_tests(control_results_answered(parked, answers))
    state.domain.record_statistics(statistics_answered(parked, answers))
    record_eda_comparison(parked, answers, state)
    for enriched in enrichments_answered(parked, answers):
        state.turn_markers.record_listed_genes(
            enriched.wdk_step_id, enriched.term_genes()
        )
    return with_briefs(parked, durable_tool_results(parked, answers), reports)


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


def pending_durable_call(
    *,
    output: DeferredToolRequests,
    deps: LeadDeps,
    messages: list[ModelMessage],
    phase: str,
) -> PendingDurableCall | None:
    """The durable calls a deferred run waits on the worker for."""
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
    if not own:
        return None
    return approvals.parked_durable_call(
        call=own_parts[0],
        phase=phase,
        messages=messages,
        durable_calls=own,
    )
