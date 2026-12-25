"""Opt-in Plan & execute graph node: balanced planner + fast executor + live checklist."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.stream_events import turn_status_event
from assistant_core.memory.schemas import MemoryValue
from langgraph.config import get_stream_writer
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import FunctionToolset, RunContext

from strategist.ai.capabilities.metering import SpendMeter, spend_charged_on_exit
from strategist.ai.capabilities.telemetry import TurnDiagnostics, build_turn_telemetry
from strategist.ai.graph._explore_run import ExploreRun, turn_meter
from strategist.ai.graph._explore_stream import (
    StreamConfig,
    show_the_reply,
    stream_explore_run,
)
from strategist.ai.graph._explore_turn import (
    explore_exchange,
    explore_state_delta,
    record_explore_turn,
)
from strategist.ai.graph._lead_memory import memory_index, retrieve_memories
from strategist.ai.graph._plan_execute_planner import (
    ReviewContext,
    draft_execution_plan,
    emit_execution_plan,
    needs_sparse_review,
    review_execution_plan,
)
from strategist.ai.graph._result_preview import show_a_changed_result
from strategist.ai.graph.arrival import record_the_strategy_found
from strategist.ai.graph.explore_node import restored_drafts
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.stream_events import recalled_memories_event
from strategist.ai.graph.turn_node import turn_node
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.linked_pages import read_linked_pages
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.lead.turn_budget import lead_usage_limits
from strategist.ai.single.agent import a_check_may_send_back, build_single_agent
from strategist.ai.single.follow_up_generator import (
    FollowUpRun,
    maybe_offer_post_reply_follow_ups,
)
from strategist.ai.single.model import LeadModelContext, resolve_explore_model_context
from strategist.ai.single.shared_pins import ExploreAgent
from strategist.domain.execution_plan import ExecutionPlan, PlanStepStatus
from strategist.domain.modes import PLAN_EXECUTE_PHASE
from strategist.domain.provider_keys import KEYABLE_PROVIDERS
from strategist.platform.model_catalog import compaction_target
from strategist.platform.model_keys import turn_paid_by
from strategist.platform.tiers import (
    EXPLORE_ROLE,
    PlanExecutePair,
    resolve_plan_execute_pair,
)
from strategist.services.strategies.session_factory import (
    refuse_a_build_on_an_unreadable_plan,
)

_FINALIZE: Literal["finalize_turn"] = "finalize_turn"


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


async def _recalled(
    state: PipelineState, runtime: Runtime[Context], writer: Any
) -> list[MemoryValue]:
    stored, index = await asyncio.gather(
        retrieve_memories(state, runtime), memory_index(state, runtime)
    )
    state.domain.memory_index = index
    fresh = state.domain.memories_to_show(stored)
    if fresh:
        emit_chunk(writer, recalled_memories_event(memories=fresh))
    return [s.value for s in stored]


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


def _stream_config(ctx: _PlanRun, turn: Any) -> StreamConfig:
    return StreamConfig(
        agent=ctx.agent,
        deps=ctx.deps,
        turn=turn,
        model=ctx.model,
        meter=ctx.meter,
        diagnostics=ctx.diagnostics,
        phase=PLAN_EXECUTE_PHASE,
        held=a_check_may_send_back,
        compaction_tokens=compaction_target(ctx.model.model_id),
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
            followup_run = ExploreRun(
                stored=run.history_delta().get("thread_messages_json", run.stored),
                resumed=None,
            )
            followup_run.capture.lead_model = ctx.model.model_id
            shown = await stream_explore_run(
                _stream_config(ctx, followup_turn), followup_run, ctx.writer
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
    refuse_a_build_on_an_unreadable_plan(context.strategy_session)
    turn = record_explore_turn(state)
    fresh = turn.answered is None
    if fresh:
        memories, linked_pages = await asyncio.gather(
            _recalled(state, runtime, writer),
            read_linked_pages(state.user_prompt),
        )
    else:
        memories = list(state.retrieved_memories)
        linked_pages = await read_linked_pages(state.user_prompt)
    deps = LeadDeps(
        state=state,
        runtime=context,
        retrieved_memories=memories,
        linked_pages=linked_pages,
        drafts=restored_drafts(state, fresh=fresh),
    )
    if fresh:
        state.domain.record_request_text(state.user_prompt)
        await record_the_strategy_found(
            state.turn_markers, context, state.conversation_id
        )

    pair = _resolve_pair(state, context)
    agent = build_agent()
    model = resolve_explore_model_context(
        agent,
        model_override=pair.executor.model_id,
        reasoning_effort=pair.executor.reasoning_effort,
        code_execution_enabled=state.code_execution_enabled,
    )
    bind_scripted_scope(context.site_id, state.user_prompt)
    run = ExploreRun(stored=state.thread_messages_json, resumed=turn.answered)
    run.capture.lead_model = model.model_id
    run.capture.lead_reasoning_effort = model.reasoning_effort
    meter = turn_meter(state, context.db_session_factory, writer, run.capture)
    diagnostics = TurnDiagnostics()

    plan_ctx = _PlanRun(
        agent=agent,
        deps=deps,
        turn=turn,
        model=model,
        pair=pair,
        meter=meter,
        diagnostics=diagnostics,
        writer=writer,
    )

    try:
        async with spend_charged_on_exit(
            meter.absorb, meter.charge, on_embedding=meter.add_embedding_tokens
        ):
            initial_plan = await _ensure_plan(state, plan_ctx, fresh=fresh)
            shown, plan = await _run_executor_with_optional_replan(
                plan_ctx, run, initial_plan=initial_plan
            )
            if run.parked is None and run.stop is None:
                settled = plan.mark_remaining_done()
                if settled != plan:
                    deps.state.domain.active_plan = settled
                    emit_execution_plan(writer, settled)
            reply = show_the_reply(writer, deps, run, shown)
            await maybe_offer_post_reply_follow_ups(
                deps,
                writer=writer,
                reply=reply,
                run=FollowUpRun(
                    model_id=model.model_id,
                    meter=meter,
                    halted=run.parked is not None or run.stop is not None,
                ),
            )
            show_a_changed_result(
                writer,
                context.strategy_session,
                state.turn_markers,
                state.conversation_id,
            )
            state.domain.record_exchange(
                explore_exchange(
                    state, reply=reply, parked=run.parked, answered=turn.answered
                )
            )
    except asyncio.CancelledError:
        return Command(goto=_FINALIZE, update=run.history_delta(cancelled=True))
    telemetry = build_turn_telemetry(
        meter=meter,
        diagnostics=diagnostics,
        model_id=model.model_id,
        reasoning_effort=model.reasoning_effort,
        paid_by=turn_paid_by(model.model_id),
    )
    delta = {
        **explore_state_delta(
            state,
            deps,
            parked=run.parked,
            answered=turn.answered,
            spent=meter,
            memories=memories,
        ),
        **run.history_delta(),
        "turn_telemetry": telemetry,
    }
    return Command(goto=_FINALIZE, update=delta)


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
