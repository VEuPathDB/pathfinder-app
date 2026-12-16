"""The parked durable call, and the results the completion turn resumes with."""

from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

from assistant_core.graph.turn_state import (
    DurableCall,
    DurableDeferral,
    DurableTaskResult,
    PendingDurableCall,
)
from pydantic_ai.messages import (
    ModelMessagesTypeAdapter,
    ModelRequest,
    ToolCallPart,
    ToolReturn,
    UserPromptPart,
)
from pydantic_ai.tools import DeferredToolRequests
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.ai.graph._explore_turn import record_explore_turn
from strategist.ai.graph._lead_durable import pending_durable_call
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.strategy.session import StrategySession

_TASK_ID = UUID("0c6100d2-0000-4000-8000-000000000001")
_HISTORY = ModelMessagesTypeAdapter.dump_json(
    [ModelRequest(parts=[UserPromptPart(content="compare febrile and normal")])],
).decode()


def _quota_offline() -> AsyncSession:
    msg = "no database in this unit test"
    raise OperationalError(msg, None, Exception(msg))


def _state() -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_prompt="compare febrile and normal",
        user_message_id=uuid4(),
    )


def _deps(state: PipelineState) -> LeadDeps:
    context = Context(
        site_id="plasmodb",
        user_id=uuid4(),
        strategy_session=StrategySession(site_id="plasmodb"),
        db_session_factory=_quota_offline,
        cancel_event=asyncio.Event(),
    )
    return LeadDeps(state=state, runtime=context, retrieved_memories=[])


def _call(tool_call_id: str, tool_name: str = "run_study_comparison") -> ToolCallPart:
    return ToolCallPart(
        tool_name=tool_name,
        args={"method": "DESeq"},
        tool_call_id=tool_call_id,
    )


def _parked() -> PendingDurableCall:
    return PendingDurableCall(
        phase="single",
        tool_call_id="call_compute",
        tool_name="run_study_comparison",
        tool_args={"method": "DESeq"},
        prior_messages_json=_HISTORY,
        durable_calls=[
            DurableCall(
                tool_call_id="call_compute",
                tool_name="run_study_comparison",
                args={"method": "DESeq"},
                task_id=_TASK_ID,
                durable_tool_name="run_study_comparison",
            ),
        ],
    )


def test_the_parked_call_carries_the_task_and_the_registered_tool_name() -> None:
    state = _state()
    deps = _deps(state)
    deps.durable_deferrals["call_sweep"] = DurableDeferral(
        task_id=_TASK_ID,
        tool_name="optimize_search_parameters",
    )
    output = DeferredToolRequests(
        calls=[_call("call_sweep", "optimize_search_parameters")],
    )

    parked = pending_durable_call(output=output, deps=deps, messages=[], phase="single")

    assert parked is not None
    assert parked.task_ids == [_TASK_ID]
    assert parked.tool_call_id == "call_sweep"
    assert parked.tool_name == "optimize_search_parameters"
    assert [c.durable_tool_name for c in parked.durable_calls] == [
        "optimize_search_parameters"
    ]
    assert parked.phase == "single"


def test_two_durable_lead_calls_in_one_response_are_both_parked() -> None:
    state = _state()
    deps = _deps(state)
    tasks = {"call_a": uuid4(), "call_b": uuid4()}
    for call_id, task_id in tasks.items():
        deps.durable_deferrals[call_id] = DurableDeferral(
            task_id=task_id,
            tool_name="run_study_comparison",
        )
    output = DeferredToolRequests(calls=[_call("call_a"), _call("call_b")])

    parked = pending_durable_call(output=output, deps=deps, messages=[], phase="single")

    assert parked is not None
    assert [c.tool_call_id for c in parked.durable_calls] == ["call_a", "call_b"]
    assert parked.task_ids == [tasks["call_a"], tasks["call_b"]]
    assert parked.owns(tasks["call_b"]) is True


def test_a_call_no_worker_holds_is_not_a_durable_park() -> None:
    state = _state()
    deps = _deps(state)
    output = DeferredToolRequests(calls=[_call("call_verify", "verify_strategy")])

    assert (
        pending_durable_call(output=output, deps=deps, messages=[], phase="single")
        is None
    )
    assert deps.durable_deferrals == {}


_COMPUTE_RESULT = {
    "genesTested": 5511,
    "retainedUp": 529,
    "retainedDown": 1014,
    "comparison": {"groupA": ["normal"], "groupB": ["febrile"]},
}


def test_the_completion_turn_answers_the_parked_call_id() -> None:
    state = _state()
    state.pending_durable_call = _parked()
    state.durable_result = DurableTaskResult(
        task_id=_TASK_ID,
        status="success",
        result=_COMPUTE_RESULT,
    )

    resumption = record_explore_turn(state)

    assert resumption.answered is state.pending_durable_call
    assert resumption.results is not None
    answer = resumption.results.calls["call_compute"]
    assert isinstance(answer, ToolReturn)
    assert answer.return_value == {
        "status": "success",
        "result": _COMPUTE_RESULT,
    }
    summaries = [
        chunk
        for chunk in (answer.metadata or [])
        if getattr(chunk, "type", "") == "data-tool-summary"
    ]
    assert len(summaries) == 1


def test_a_failed_job_reaches_the_model_as_a_failed_result() -> None:
    state = _state()
    state.pending_durable_call = _parked()
    state.durable_result = DurableTaskResult(
        task_id=_TASK_ID,
        status="failed",
        error="EDA compute job no-such-job failed",
    )

    resumption = record_explore_turn(state)

    assert resumption.results is not None
    answer = resumption.results.calls["call_compute"]
    assert isinstance(answer, ToolReturn)
    assert answer.return_value == {
        "status": "failed",
        "error": "EDA compute job no-such-job failed",
    }
    assert answer.metadata == []


def test_a_result_for_another_task_leaves_the_call_parked() -> None:
    state = _state()
    state.pending_durable_call = _parked()
    state.durable_result = DurableTaskResult(task_id=uuid4(), status="success")

    resumption = record_explore_turn(state)

    assert resumption.answered is None
    assert resumption.results is None
    assert state.resumes_parked_call is False
