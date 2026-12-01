"""LangGraph node that runs the Lead Agent for a single chat turn.

The Lead is the only LLM in the dispatcher; sub-agents run as tools the
Lead invokes inside its single ``run_stream_events`` call. This module owns
the turn driver (``_drive_lead_stream``) and ``make_lead_node``, which binds
the driver to the hooks the graph was built with; run accounting lives in
``_lead_capture``, sub-agent event rendering in ``_lead_events``, model
selection in ``_lead_model``, and memory retrieval plus approval resolution in
``_lead_turn``.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Sequence
from functools import partial
from typing import Any, Literal, Protocol
from uuid import UUID, uuid4

from assistant_core.conversation.vercel_adapter import (
    DeferredToolHint,
    PhaseStreamEmitter,
)
from assistant_core.graph import approvals
from assistant_core.graph.emit import emit_chunk, emit_turn_usage
from assistant_core.graph.pre_turn import PreTurnHook
from assistant_core.graph.stream_events import turn_status_event
from assistant_core.graph.turn_agent import TurnAgentFactory
from assistant_core.graph.turn_state import ParkedCall, PendingDurableCall
from assistant_core.platform.logging import get_logger
from langgraph.config import get_stream_writer
from langgraph.errors import GraphBubbleUp
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic_ai import AgentRunResultEvent
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.messages import AgentStreamEvent, UserContent
from pydantic_ai.usage import RunUsage

from strategist.ai.capabilities.decisions_spend import spend_charged_on_exit
from strategist.ai.graph._lead_answers import typed_reply
from strategist.ai.graph._lead_capture import (
    LeadRunCapture,
    _emit_residual_prose,
    _persist_residual_quota,
    absorb_outside_spend,
    emit_lead_usage,
    sub_agent_usage_recorder,
)
from strategist.ai.graph._lead_card_hold import CardHold
from strategist.ai.graph._lead_delta import _build_state_delta
from strategist.ai.graph._lead_durable import (
    durable_resume_hints,
)
from strategist.ai.graph._lead_emit import (
    emit_each,
    release_the_cards,
    without_calls_of,
)
from strategist.ai.graph._lead_exchange import turn_exchange
from strategist.ai.graph._lead_facts import preview_the_facts, show_the_facts
from strategist.ai.graph._lead_memory import (
    indexed,
    memory_index,
    recalled,
    retrieve_memories,
)
from strategist.ai.graph._lead_model import resolve_lead_model_context
from strategist.ai.graph._lead_reading import MessageNotReadError, read_the_words
from strategist.ai.graph._lead_reply_gate import LeadReplyGate
from strategist.ai.graph._lead_runs import LeadRuns
from strategist.ai.graph._lead_site import (
    a_dead_site_changes_nothing,
    naming_a_dead_site,
)
from strategist.ai.graph._lead_stops import (
    absorb_loop_stop,
    final_reply,
    noting_a_decline,
    noting_a_provider_failure,
    run_stop_reply,
    strategy_change,
)
from strategist.ai.graph._lead_turn import (
    TurnResumption,
    resolve_turn_resumption,
    turn_ends_before_the_run,
)
from strategist.ai.graph._reply_stream import ReplyStream, admitted
from strategist.ai.graph.rebuild import rebuilt_state
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.stream_events import (
    ledger_update_event,
    recalled_memories_event,
)
from strategist.ai.graph.turn_status import (
    READING_THE_THREAD,
    RECALLING_AND_READING,
    turn_step_status,
)
from strategist.ai.lead.derive import derive_ledger
from strategist.ai.lead.lead_agent import LEAD_ANSWER_TOOL, LeadAgent
from strategist.ai.lead.linked_pages import read_linked_pages
from strategist.ai.lead.recorded_cards import completed_hint
from strategist.ai.lead.scripted_scope import bind_scripted_scope
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_budget import lead_usage_limits
from strategist.domain.strategy.questions import OpenQuestion
from strategist.services.strategies.session_factory import (
    refuse_a_build_on_an_unreadable_plan,
)

logger = get_logger(__name__)

_FINALIZE: Literal["finalize_turn"] = "finalize_turn"


class LeadNode(Protocol):
    """The call shape LangGraph invokes the turn node with."""

    def __call__(
        self,
        state: PipelineState,
        *,
        runtime: Runtime[Context],
    ) -> Awaitable[Command[Literal["finalize_turn"]]]: ...


def _run_prompt(
    state: PipelineState, resumption: TurnResumption
) -> str | Sequence[UserContent] | None:
    """The message the Lead's run starts from: the user's files and text.

    A turn that resumes a deferred tool carries the answer, not a new prompt,
    unless the user answered by sending a message instead of clicking.
    """
    if resumption.parked is not None and resumption.user_prompt is None:
        return None
    return state.user_content


def _resume_hints(
    parked: ParkedCall | None, recorded: Sequence[OpenQuestion]
) -> list[DeferredToolHint]:
    """What the resumed stream needs to re-announce the calls it answers."""
    if parked is None:
        return []
    if isinstance(parked, PendingDurableCall):
        return durable_resume_hints(parked)
    return [completed_hint(approvals.deferred_hint(parked), recorded)]


def _calls_of_an_earlier_message(
    state: PipelineState,
    parked: ParkedCall | None,
    hints: list[DeferredToolHint],
) -> frozenset[str]:
    if isinstance(parked, PendingDurableCall) or typed_reply(state) is None:
        return frozenset()
    return frozenset(hint.tool_call_id for hint in hints)


def _turn_emitter(
    state: PipelineState, message_id: UUID, hints: list[DeferredToolHint]
) -> PhaseStreamEmitter:
    prompt_id = None if state.resumes_parked_call else state.user_message_id
    return PhaseStreamEmitter(
        message_id=str(message_id),
        deferred_hints=hints,
        prompt_message_id=None if prompt_id is None else str(prompt_id),
    )


async def _drive_lead_stream(
    *,
    state: PipelineState,
    agent: LeadAgent,
    deps: LeadDeps,
    capture: LeadRunCapture,
    writer: Any,
    message_id: UUID,
) -> None:
    resumption = await resolve_turn_resumption(state=state, deps=deps)
    if turn_ends_before_the_run(resumption, capture, writer):
        return
    parked = resumption.parked
    hints = _resume_hints(parked, state.domain.open_questions)
    emitter = _turn_emitter(state, message_id, hints)
    hold = CardHold(resumed={hint.tool_call_id for hint in hints})
    gate = LeadReplyGate(
        reply=ReplyStream(
            show_facts=partial(preview_the_facts, writer, deps, capture),
            name=f"lead-prose-{message_id}",
        ),
        deps=deps,
        capture=capture,
        answer_tool=LEAD_ANSWER_TOOL,
    )
    deferred_results = resumption.results
    capture.parked_call_answered = deferred_results is not None
    resume_prompt = _run_prompt(state, resumption)
    capture.answered_call = parked if resume_prompt is None else None
    resume_messages = approvals.resume_history(parked) if parked is not None else None
    bind_scripted_scope(deps.runtime.site_id, state.user_prompt)
    usage_acc = RunUsage()
    limits = lead_usage_limits()
    lead_model = resolve_lead_model_context(
        agent,
        model_override=deps.runtime.phase_models.get("lead"),
        reasoning_effort=deps.runtime.phase_reasoning.get("lead"),
    )
    agent_model = lead_model.model_id
    capture.lead_model = agent_model
    capture.lead_reasoning_effort = lead_model.reasoning_effort
    sub_agent_tool_calls: dict[str, str] = {}
    emit_chunk(
        writer,
        turn_status_event(label="Thinking...", waiting_on_llm=True, model=agent_model),
    )

    guard = deps.tool_repetition_guard

    runs = LeadRuns(
        agent=agent,
        deps=deps,
        state=state,
        capture=capture,
        writer=writer,
        limits=limits,
        usage=usage_acc,
        model_id=agent_model,
        tool_calls=sub_agent_tool_calls,
    )

    async def _agent_events() -> AsyncGenerator[
        AgentStreamEvent | AgentRunResultEvent[Any]
    ]:
        # The budget stop is absorbed here, not around the emitter: the emitter
        # answers an exception of the run with an error chunk of its own. A
        # stream that ends instead leaves the turn its own reply.
        try:
            await read_the_words(
                state,
                deps,
                new_message=resume_prompt is not None,
                model_id=agent_model,
                capture=capture,
            )
            async for event in runs.events(
                resume_prompt, resume_messages, deferred_results
            ):
                yield event
            checked = runs.check_owed()
            if checked is not None:
                capture.response = None
                async for event in runs.events(None, checked, None):
                    yield event
        except (
            UsageLimitExceeded,
            UnexpectedModelBehavior,
            MessageNotReadError,
        ) as exc:
            capture.response = run_stop_reply(
                exc, deps, usage_acc, limits, capture.refusals
            )
        finally:
            capture.record_run_spend(usage_acc)

    try:
        with lead_model.override:
            async for v6_chunk in without_calls_of(
                _calls_of_an_earlier_message(state, parked, hints),
                emitter.chunks(
                    noting_a_decline(
                        naming_a_dead_site(
                            noting_a_provider_failure(_agent_events(), capture),
                            capture,
                        ),
                        capture,
                    )
                ),
            ):
                emit_each(
                    writer,
                    admitted(gate, hold, v6_chunk),
                    sub_agent_tool_calls,
                    capture,
                )
            release_the_cards(writer, hold, deps, capture, sub_agent_tool_calls)
    # The emitter re-raises the graph's control-flow signal and answers every
    # other exception of the run with an error chunk, so these two handlers see
    # that signal and a failure of the loop that writes the chunks.
    except GraphBubbleUp:
        raise
    except Exception:
        logger.exception("lead turn raised while emitting")
        raise
    absorb_loop_stop(deps.state, capture, guard)


async def _run_lead_turn(
    state: PipelineState,
    runtime: Runtime[Context],
    *,
    pre_turn: PreTurnHook[PipelineState, Context],
    build_agent: TurnAgentFactory[LeadAgent],
) -> Command[Literal["finalize_turn"]]:
    writer = get_stream_writer()
    refuse_a_build_on_an_unreadable_plan(runtime.context.strategy_session)
    state = rebuilt_state(state)
    if state.resumes_parked_call:
        emit_chunk(writer, turn_step_status(READING_THE_THREAD))
        memories = list(state.retrieved_memories)
        with a_dead_site_changes_nothing():
            working_state = await pre_turn(state, runtime.context)
    else:
        emit_chunk(writer, turn_step_status(RECALLING_AND_READING))
        with a_dead_site_changes_nothing():
            stored, index, working_state = await asyncio.gather(
                retrieve_memories(state, runtime),
                memory_index(state, runtime),
                pre_turn(state, runtime.context),
            )
        stored = recalled(stored, working_state.domain)
        memories = [s.value for s in stored]
        working_state.domain.memory_index = indexed(index, working_state.domain)
        fresh = working_state.domain.memories_to_show(stored)
        if fresh:
            emit_chunk(writer, recalled_memories_event(memories=fresh))
    capture = LeadRunCapture()
    message_id = uuid4()

    record_sub_agent_usage = sub_agent_usage_recorder(capture, state, writer)
    deps = LeadDeps(
        state=working_state,
        intent=state.domain.user_intent,
        runtime=runtime.context,
        retrieved_memories=memories,
        record_sub_agent_usage=record_sub_agent_usage,
        sub_agent_usage_by_call=capture.sub_agent_usage_by_call,
        linked_pages=await read_linked_pages(state.user_prompt),
    )

    async with spend_charged_on_exit(
        partial(absorb_outside_spend, capture),
        partial(_persist_residual_quota, runtime.context, state, capture),
    ):
        await _drive_lead_stream(
            state=state,
            agent=build_agent(),
            deps=deps,
            capture=capture,
            writer=writer,
            message_id=message_id,
        )

    capture.response = final_reply(
        capture, deps.unanswered_stage, change=strategy_change(deps.state)
    )

    if capture.response is not None:
        show_the_facts(writer, deps, capture)
    _emit_residual_prose(writer, capture, message_id=message_id)
    if capture.declined is None:
        deps.state.domain.record_exchange(turn_exchange(deps.state, capture))
    residual_tokens, residual_cost = capture.residual_totals(state)
    emit_turn_usage(writer, residual_tokens, residual_cost)
    emit_lead_usage(writer, capture, capture.tokens, str(capture.cost_usd))
    if capture.declined is None:
        final_ledger = derive_ledger(deps.state, deps.intent)
        emit_chunk(writer, ledger_update_event(ledger=final_ledger))
    delta = _build_state_delta(
        state=state,
        deps=deps,
        capture=capture,
        memories=memories,
    )
    return Command(goto=_FINALIZE, update=delta)


def make_lead_node(
    *,
    pre_turn: PreTurnHook[PipelineState, Context],
    build_agent: TurnAgentFactory[LeadAgent],
) -> LeadNode:
    """Bind the turn driver to the hooks the product wired at build time."""

    async def lead_node(
        state: PipelineState,
        runtime: Runtime[Context],
    ) -> Command[Literal["finalize_turn"]]:
        return await _run_lead_turn(
            state,
            runtime,
            pre_turn=pre_turn,
            build_agent=build_agent,
        )

    return lead_node
