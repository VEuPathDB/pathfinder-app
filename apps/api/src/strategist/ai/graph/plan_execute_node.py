"""Opt-in Plan & execute graph node: balanced planner + fast executor + live checklist."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.stream_events import turn_status_event
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import FunctionToolset, RunContext

from strategist.ai.capabilities.metering import SpendMeter, spend_charged_on_exit
from strategist.ai.capabilities.telemetry import TurnDiagnostics
from strategist.ai.graph._explore_run import ExploreRun, turn_meter
from strategist.ai.graph._explore_stream import StreamConfig, stream_explore_run
from strategist.ai.graph._explore_turn import record_explore_turn
from strategist.ai.graph._plan_execute_planner import (
    ReviewContext,
    draft_execution_plan,
    emit_execution_plan,
    needs_sparse_review,
    review_execution_plan,
)
from strategist.ai.graph._turn_setup import (
    FINALIZE_NODE,
    TurnFinalization,
    finalize_turn_command,
    finish_turn_reply,
    prepare_turn,
    start_explore_run,
)
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_node import turn_node
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.lead.turn_budget import lead_usage_limits
from strategist.ai.single.agent import a_check_may_send_back, build_single_agent
from strategist.ai.single.model import LeadModelContext, resolve_explore_model_context
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.execution_plan import ExecutionPlan, PlanStepStatus
from strategist.domain.modes import PLAN_EXECUTE_PHASE
from strategist.domain.provider_keys import KEYABLE_PROVIDERS
from strategist.platform.model_catalog import compaction_target
from strategist.platform.tiers import (
    EXPLORE_ROLE,
    PlanExecutePair,
    resolve_plan_execute_pair,
)


class PlanExecuteNode(Protocol):
    def __call__(
        self,
        state: PipelineState,
        *,
        runtime: Runtime[Context],
    ) -> Awaitable[Command[Literal["finalize_turn"]]]: ...


def _resolve_pair(state: PipelineState, context: Context) -> PlanExecutePair:
    if state.plan_execute_provider is not None:
        return resolve_plan_execute_pair(state.plan_execute_provider)
    model_id = context.phase_models.get(EXPLORE_ROLE, "")
    provider = model_id.partition(":")[0]
    for keyable in KEYABLE_PROVIDERS:
        if keyable == provider:
            return resolve_plan_execute_pair(keyable)
    return resolve_plan_execute_pair(None)


def _plan_toolset(writer: Any) -> FunctionToolset[LeadDeps]:
    toolset: FunctionToolset[LeadDeps] = FunctionToolset()

    @toolset.tool
    async def update_plan_step(
        ctx: RunContext[LeadDeps],
        step_id: str,
        status: PlanStepStatus,
        note: str = "",
        next_step_id: str | None = None,
    ) -> str:
        """Update one step in the live checklist (and optionally start ``next_step_id``)."""
        plan = ctx.deps.state.domain.active_plan
        if plan is None:
            return "No active execution plan."
        updated = plan.with_step_status(
            step_id,
            status,
            note=note or None,
            next_step_id=next_step_id or None,
        )
        ctx.deps.state.domain.active_plan = updated
        emit_execution_plan(writer, updated)
        return updated.checklist_text()

    return toolset


@dataclass(frozen=True, kw_only=True)
class _PlanRun:
    agent: ExploreAgent
    deps: LeadDeps
    turn: Any
    model: LeadModelContext
    pair: PlanExecutePair
    meter: SpendMeter
    diagnostics: TurnDiagnostics
    writer: Any


async def _ensure_plan(
    state: PipelineState,
    ctx: _PlanRun,
    *,
    fresh: bool,
) -> ExecutionPlan:
    existing = state.domain.active_plan
    if not fresh and existing is not None:
        return existing
    emit_chunk(
        ctx.writer,
        turn_status_event(
            label="Planning steps",
            waiting_on_llm=True,
            model=ctx.pair.planner.model_id,
        ),
    )
    plan = await draft_execution_plan(
        state,
        ctx.deps,
        planner=ctx.pair.planner,
        executor=ctx.pair.executor,
        meter=ctx.meter,
        diagnostics=ctx.diagnostics,
    )
    ctx.deps.state.domain.active_plan = plan
    emit_execution_plan(ctx.writer, plan)
    return plan


def _stream_config(
    ctx: _PlanRun, turn: Any, *, model: LeadModelContext | None = None
) -> StreamConfig:
    resolved = ctx.model if model is None else model
    return StreamConfig(
        agent=ctx.agent,
        deps=ctx.deps,
        turn=turn,
        model=resolved,
        meter=ctx.meter,
        diagnostics=ctx.diagnostics,
        phase=PLAN_EXECUTE_PHASE,
        held=a_check_may_send_back,
        compaction_tokens=compaction_target(resolved.model_id),
        usage_limits=lead_usage_limits(),
        extra_toolsets=[_plan_toolset(ctx.writer)],
    )


async def _run_executor_with_optional_replan(
    ctx: _PlanRun,
    run: ExploreRun,
    *,
    initial_plan: ExecutionPlan,
) -> tuple[Any, ExecutionPlan]:
    emit_chunk(
        ctx.writer,
        turn_status_event(
            label="Working through plan",
            waiting_on_llm=True,
            model=ctx.model.model_id,
        ),
    )
    shown = await stream_explore_run(_stream_config(ctx, ctx.turn), run, ctx.writer)
    current_plan = ctx.deps.state.domain.active_plan or initial_plan
    if needs_sparse_review(current_plan, run):
        verdict = await review_execution_plan(
            ReviewContext(
                plan=current_plan,
                run=run,
                planner=ctx.pair.planner,
                meter=ctx.meter,
                diagnostics=ctx.diagnostics,
            )
        )
        if verdict.action == "replan" and verdict.revised_steps:
            revised = current_plan.with_revised_steps(verdict.revised_steps)
            ctx.deps.state.domain.active_plan = revised
            emit_execution_plan(ctx.writer, revised)
            followup_turn = record_explore_turn(
                ctx.deps.state.model_copy(
                    update={
                        "user_prompt": (
                            f"Continue with the revised plan. {verdict.guidance}".strip()
                        ),
                        "pending_approval": None,
                        "pending_durable_call": None,
                    }
                )
            )
            followup_model = resolve_explore_model_context(
                ctx.agent,
                model_override=ctx.pair.executor.model_id,
                reasoning_effort=ctx.pair.executor.reasoning_effort,
                code_execution_enabled=ctx.deps.state.code_execution_enabled,
            )
            followup_run = start_explore_run(
                run.history_delta().get("thread_messages_json", run.stored),
                resumed=None,
                model=followup_model,
            )
            shown = await stream_explore_run(
                _stream_config(ctx, followup_turn, model=followup_model),
                followup_run,
                ctx.writer,
            )
            run.output = followup_run.output
            run.parked = followup_run.parked
            run.stop = followup_run.stop
            run.result_messages = followup_run.result_messages
            current_plan = ctx.deps.state.domain.active_plan or revised
    return shown, current_plan


async def _run_plan_execute_turn(
    state: PipelineState,
    runtime: Runtime[Context],
    build_agent: Callable[[], ExploreAgent],
) -> Command[Literal["finalize_turn"]]:
    writer = get_stream_writer()
    context = runtime.context
    prepared = await prepare_turn(state, runtime, writer)
    pair = _resolve_pair(state, context)
    agent = build_agent()
    model = resolve_explore_model_context(
        agent,
        model_override=pair.executor.model_id,
        reasoning_effort=pair.executor.reasoning_effort,
        code_execution_enabled=state.code_execution_enabled,
    )
    bind_scripted_scope(context.site_id, state.user_prompt)
    run = start_explore_run(
        state.thread_messages_json, resumed=prepared.turn.answered, model=model
    )
    meter = turn_meter(state, context.db_session_factory, writer, run.capture)
    diagnostics = TurnDiagnostics()

    plan_ctx = _PlanRun(
        agent=agent,
        deps=prepared.deps,
        turn=prepared.turn,
        model=model,
        pair=pair,
        meter=meter,
        diagnostics=diagnostics,
        writer=writer,
    )
    fin = TurnFinalization(
        state=state,
        context=context,
        deps=prepared.deps,
        turn=prepared.turn,
        model=model,
        meter=meter,
        diagnostics=diagnostics,
        memories=prepared.memories,
        writer=writer,
    )

    try:
        async with spend_charged_on_exit(
            meter.absorb, meter.charge, on_embedding=meter.add_embedding_tokens
        ):
            initial_plan = await _ensure_plan(state, plan_ctx, fresh=prepared.fresh)
            shown, plan = await _run_executor_with_optional_replan(
                plan_ctx, run, initial_plan=initial_plan
            )
            if run.parked is None and run.stop is None:
                settled = plan.mark_remaining_done()
                if settled != plan:
                    prepared.deps.state.domain.active_plan = settled
                    emit_execution_plan(writer, settled)
            await finish_turn_reply(fin, run, shown)
    except asyncio.CancelledError:
        return Command(goto=FINALIZE_NODE, update=run.history_delta(cancelled=True))
    return finalize_turn_command(fin, run)


def make_plan_execute_node(
    build_agent: Callable[[], ExploreAgent] = build_single_agent,
) -> PlanExecuteNode:
    @turn_node
    async def plan_execute_node(
        state: PipelineState, *, runtime: Runtime[Context]
    ) -> Command[Literal["finalize_turn"]]:
        return await _run_plan_execute_turn(state, runtime, build_agent)

    return plan_execute_node


__all__ = ["PlanExecuteNode", "make_plan_execute_node"]
