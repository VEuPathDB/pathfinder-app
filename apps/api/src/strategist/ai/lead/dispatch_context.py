"""The deps a standalone tool runs under when an agent of the turn calls it."""

from __future__ import annotations

from pydantic_ai import RunContext

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps, one_toolset
from strategist.ai.lead.deps import (
    LeadDeps,
)
from strategist.ai.lead.retrieval_toolset import recording_retrievals


def agent_deps_for(deps: LeadDeps) -> AgentDeps:
    state = deps.state
    runtime = deps.runtime
    return AgentDeps(
        site_id=runtime.site_id,
        user_id=runtime.user_id,
        strategy_session=runtime.strategy_session,
        tool_sources=recording_retrievals(one_toolset(runtime.tool_sources), deps),
        agent_state=AgentToolState(
            discovered_searches=dict(state.domain.discovered_searches),
            goal=state.user_prompt,
            computed_comparisons=state.domain.computed_comparisons,
            written_expressions=state.domain.written_expressions,
            created_gene_sets=deps.created_gene_sets,
            request_messages=state.researcher_messages(),
            refused_searches=state.turn_markers.refused_searches,
            unavailable_criteria=state.turn_markers.unavailable_criteria,
        ),
        turn_markers=state.turn_markers,
        cancel_event=runtime.cancel_event,
        memory_store=runtime.memory_store,
        retrieved_memories=deps.retrieved_memories,
        exchanges=list(state.domain.exchanges),
        conversation_id=state.conversation_id,
        db_session_factory=runtime.db_session_factory,
        user_prompt=state.request_the_thread_answers,
        control_sets=list(state.domain.control_sets),
    )


def inner_context(ctx: RunContext[LeadDeps]) -> RunContext[AgentDeps]:
    """The Lead's context, narrowed to the deps a standalone tool takes.

    It is the same run: the usage it counts against and the budget that run
    enforces are the outer ones.
    """
    return RunContext(
        deps=agent_deps_for(ctx.deps),
        model=ctx.model,
        usage=ctx.usage,
        usage_limits=ctx.usage_limits,
        tool_call_id=ctx.tool_call_id,
    )
