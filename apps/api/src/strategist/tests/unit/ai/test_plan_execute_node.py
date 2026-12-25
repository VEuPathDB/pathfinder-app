"""Unit tests for Plan & execute graph routing, live checklist updates, and payment checks."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, cast
from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import PendingApproval
from langgraph.runtime import Runtime
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.ai.graph import (
    _explore_run,
    _plan_execute_planner,
    explore_node,
    plan_execute_node,
    route_node,
)
from strategist.ai.graph._explore_stream import stream_explore_run
from strategist.ai.graph._plan_execute_planner import PlanDraft, ReviewVerdict
from strategist.ai.graph.plan_execute_node import make_plan_execute_node
from strategist.ai.graph.route_node import route_turn_node
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.model import LeadModelContext
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.domain.execution_plan import ExecutionPlan
from strategist.domain.modes import PLAN_EXECUTE_PHASE
from strategist.platform.tiers import resolve_plan_execute_pair
from strategist.tests._support.explore_turns import (
    chunks_of,
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai.graph import _route_turns
from strategist.transport.http.routers import chat as chat_router

turn = _route_turns.turn


async def test_route_turn_node_routes_plan_execute_and_resumes_its_phase(
    monkeypatch: pytest.MonkeyPatch,
    turn: _route_turns.RouteTurn,
) -> None:
    del turn

    async def _no_off_topic(*_args: object) -> bool:
        return False

    monkeypatch.setattr(route_node, "read_off_topic", _no_off_topic)

    default_cmd = await route_turn_node(
        _route_turns.state("auto", "Find kinases"), _route_turns.runtime()
    )
    assert default_cmd.goto == "single"

    plan_state = _route_turns.state("auto", "Find kinases").model_copy(
        update={"plan_execute": True, "plan_execute_provider": "google"}
    )
    plan_cmd = await route_turn_node(plan_state, _route_turns.runtime())
    assert plan_cmd.goto == "plan_execute"

    card: PendingApproval = _route_turns.approval(phase=PLAN_EXECUTE_PHASE)
    resumed = _route_turns.state(
        "build",
        pending_approval=card,
        approval_responses=_route_turns.answer(card),
    )
    resume_cmd = await route_turn_node(resumed, _route_turns.runtime())
    assert resume_cmd.goto == "plan_execute"


async def test_paid_turn_user_checks_both_planner_and_executor_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checked_models: list[str] = []

    async def _fake_paid(_session: object, _user_id: object, models: Any) -> None:
        checked_models.extend(models)

    monkeypatch.setattr(chat_router, "require_turn_paid", _fake_paid)
    body = ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "siteId": "plasmodb",
            "planExecute": True,
            "planExecuteProvider": "anthropic",
        }
    )
    spec = build_strategist_spec()

    await chat_router.paid_turn_user(
        body=body,
        session=cast("Any", None),
        user_id=uuid4(),
        spec=spec,
    )
    assert "anthropic:claude-sonnet-5-5" in checked_models
    assert "anthropic:claude-haiku-5-5" in checked_models


async def test_plan_execute_node_emits_live_checklist_and_settles_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(_explore_run, "spent_allowance", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        plan_execute_node, "get_stream_writer", lambda: doubles.payloads.append
    )
    monkeypatch.setattr(
        explore_node, "get_stream_writer", lambda: doubles.payloads.append
    )

    planner_calls: list[str] = []

    async def _fake_draft(
        _state: Any,
        _deps: Any,
        *,
        planner: Any,
        executor: Any,
        meter: Any,
        diagnostics: Any,
    ) -> ExecutionPlan:
        del meter, diagnostics
        planner_calls.append(f"{planner.model_id}->{executor.model_id}")
        draft = PlanDraft(
            goal="Check kinase expression",
            steps=["Search kinase genes", "Summarize gene counts"],
        )
        return ExecutionPlan.from_titles(
            plan_id="plan-live-1",
            goal=draft.goal,
            titles=draft.steps,
            planner_model=planner.model_id,
            executor_model=executor.model_id,
        )

    monkeypatch.setattr(plan_execute_node, "draft_execution_plan", _fake_draft)

    async def _executor_stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | dict[int, DeltaToolCall]]:
        has_tool_return = any(
            getattr(part, "part_kind", "") == "tool-return"
            for msg in messages
            for part in msg.parts
        )
        if not has_tool_return:
            yield {
                0: DeltaToolCall(
                    name="update_plan_step",
                    json_args='{"step_id": "s1", "status": "done", "note": "12 hits"}',
                    tool_call_id="tc_plan_1",
                )
            }
        else:
            yield "Here is the kinase summary."

    def _executor_respond(
        _messages: list[ModelMessage], _info: AgentInfo
    ) -> ModelResponse:
        return ModelResponse(parts=[TextPart(content="Here is the kinase summary.")])

    def _executor_ctx(agent: Any, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(
                model=FunctionModel(_executor_respond, stream_function=_executor_stream)
            ),
            model_id="google:gemini-3.5-flash-lite",
            reasoning_effort="medium",
        )

    monkeypatch.setattr(
        plan_execute_node, "resolve_explore_model_context", _executor_ctx
    )

    state = explore_state("Check kinase expression").model_copy(
        update={
            "mode": "build",
            "plan_execute": True,
            "plan_execute_provider": "google",
        }
    )
    runtime = Runtime(context=turn_runtime(user_id=state.user_id))
    command = await make_plan_execute_node(build_agent=build_single_agent)(
        state, runtime=runtime
    )

    assert planner_calls == ["google:gemini-3.8-flash->google:gemini-3.5-flash-lite"]
    plan_chunks = [
        chunk
        for chunk in chunks_of(doubles.payloads)
        if chunk.get("type") == "data-execution-plan"
    ]
    assert [c["data"]["steps"][0]["status"] for c in plan_chunks] == [
        "in_progress",
        "done",
        "done",
    ]
    assert plan_chunks[-1]["data"]["steps"] == [
        {
            "id": "s1",
            "title": "Search kinase genes",
            "status": "done",
            "note": "12 hits",
        },
        {"id": "s2", "title": "Summarize gene counts", "status": "done"},
    ]
    domain = update_of(command)["domain"]
    assert domain.active_plan == ExecutionPlan(
        id="plan-live-1",
        goal="Check kinase expression",
        planner_model="google:gemini-3.8-flash",
        executor_model="google:gemini-3.5-flash-lite",
        steps=domain.active_plan.steps,
    )


def test_needs_sparse_review_and_replan_keeps_done_steps() -> None:
    pair = resolve_plan_execute_pair("openai")
    plan = ExecutionPlan.from_titles(
        plan_id="plan-r1",
        goal="Investigate kinases",
        titles=["Read catalog", "Probe filter"],
        planner_model=pair.planner.model_id,
        executor_model=pair.executor.model_id,
    ).with_step_status("s1", "done")
    revised = plan.with_revised_steps(["Retry filter with relaxed threshold"])
    assert [(s.id, s.title, s.status) for s in revised.steps] == [
        ("s1", "Read catalog", "done"),
        ("s2", "Retry filter with relaxed threshold", "in_progress"),
    ]
    assert _plan_execute_planner.ReviewVerdict(action="finish").action == "finish"
    assert ReviewVerdict(
        action="replan", revised_steps=["Retry"], guidance="Relax threshold"
    ).revised_steps == ["Retry"]


def test_with_step_status_advances_next_step_and_instructions_require_batching() -> (
    None
):
    pair = resolve_plan_execute_pair("openai")
    plan = ExecutionPlan.from_titles(
        plan_id="plan-advance",
        goal="Investigate gametocyte surface genes",
        titles=["Search expression", "Combine filters", "Summarize"],
        planner_model=pair.planner.model_id,
        executor_model=pair.executor.model_id,
    )
    advanced = plan.with_step_status(
        "s1",
        "done",
        note="Found 1728 genes",
        next_step_id="s2",
    )
    assert [(s.id, s.status, s.note) for s in advanced.steps] == [
        ("s1", "done", "Found 1728 genes"),
        ("s2", "in_progress", None),
        ("s3", "pending", None),
    ]
    instructions = _plan_execute_planner.format_plan_instructions(plan)
    assert "next_step_id" in instructions
    assert "in the same" in instructions.lower()
    assert "never spend a separate turn" in instructions.lower()


async def test_plan_execute_replan_carries_lead_reasoning_effort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(_explore_run, "spent_allowance", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        plan_execute_node, "get_stream_writer", lambda: doubles.payloads.append
    )
    monkeypatch.setattr(
        explore_node, "get_stream_writer", lambda: doubles.payloads.append
    )

    async def _fake_draft(
        _state: Any,
        _deps: Any,
        *,
        planner: Any,
        executor: Any,
        meter: Any,
        diagnostics: Any,
    ) -> ExecutionPlan:
        del meter, diagnostics
        return ExecutionPlan.from_titles(
            plan_id="plan-replan-capture",
            goal="Check kinases",
            titles=["Search kinases"],
            planner_model=planner.model_id,
            executor_model=executor.model_id,
        )

    async def _fake_review(_ctx: Any) -> ReviewVerdict:
        return ReviewVerdict(
            action="replan",
            revised_steps=["Search kinases broadly"],
            guidance="Relax filter",
        )

    captured_runs: list[tuple[str | None, str | None]] = []

    async def _spy_stream(config: Any, run: Any, writer: Any) -> Any:
        captured_runs.append(
            (run.capture.lead_model, run.capture.lead_reasoning_effort)
        )
        return await stream_explore_run(config, run, writer)

    async def _done_stream(_m: list[ModelMessage], _i: AgentInfo) -> AsyncIterator[str]:
        yield "Done."

    def _executor_ctx(agent: Any, **_settings: object) -> LeadModelContext:
        return LeadModelContext(
            override=agent.override(
                model=FunctionModel(
                    lambda _m, _i: ModelResponse(parts=[TextPart(content="Done.")]),
                    stream_function=_done_stream,
                )
            ),
            model_id="google:gemini-3.5-flash-lite",
            reasoning_effort="high",
        )

    monkeypatch.setattr(plan_execute_node, "draft_execution_plan", _fake_draft)
    monkeypatch.setattr(plan_execute_node, "needs_sparse_review", lambda *_a: True)
    monkeypatch.setattr(plan_execute_node, "review_execution_plan", _fake_review)
    monkeypatch.setattr(plan_execute_node, "stream_explore_run", _spy_stream)
    monkeypatch.setattr(
        plan_execute_node, "resolve_explore_model_context", _executor_ctx
    )

    state = explore_state("Check kinases").model_copy(
        update={
            "mode": "build",
            "plan_execute": True,
            "plan_execute_provider": "google",
        }
    )
    runtime = Runtime(context=turn_runtime(user_id=state.user_id))
    await make_plan_execute_node(build_agent=build_single_agent)(state, runtime=runtime)

    assert captured_runs == [
        ("google:gemini-3.5-flash-lite", "high"),
        ("google:gemini-3.5-flash-lite", "high"),
    ]
