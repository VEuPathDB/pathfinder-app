"""The deps a standalone tool runs under when an agent of the turn calls it."""

from __future__ import annotations

from pydantic_ai import RunContext

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps, one_toolset
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import (
    LeadDeps,
)
from strategist.ai.lead.derive import derive_ledger
from strategist.ai.lead.intent import named_ids
from strategist.ai.lead.retrieval_toolset import recording_retrievals
from strategist.domain.message_reading import StatedRequest
from strategist.domain.strategy.constraints import (
    organism_hints_from,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.operator_reading import read_operators
from strategist.domain.strategy.reading_plan import picked_plan_text
from strategist.domain.strategy.readings import ReadValues


def _stated_goal(state: PipelineState) -> str:
    original = state.domain.original_request
    # The text alone: a sub-agent binds searches and reads no attached file.
    latest = state.user_prompt
    if not original or original == latest:
        return latest or original
    if not latest:
        return original
    return f"{original}\n\nThe user then clarified: {latest}"


def framing_goal(state: PipelineState) -> str:
    """The text a fresh spec is framed from.

    A clarification answers a request that was made earlier, so the pass reads
    the original request and the answer to it, in that order. A plan Explore
    offered that the researcher picked follows, written out.
    """
    stated = _stated_goal(state)
    picked = state.domain.picked_offer(state.user_prompt)
    if picked is None:
        return stated
    return f"{stated}\n\n{picked_plan_text(picked)}"


def _stated_request(deps: LeadDeps) -> StatedRequest:
    intent = deps.intent
    if intent is None or intent.request is None:
        return StatedRequest()
    return intent.request


def offered_readings(state: PipelineState) -> list[ReadValues]:
    answered = state.turn_markers.answered
    asked = [
        *state.domain.open_questions,
        *([] if answered is None else answered.questions),
    ]
    return [
        read
        for question in asked
        for option in question.options
        if (read := option.offered_reading()) is not None
    ]


def agent_deps_for(deps: LeadDeps) -> AgentDeps:
    state = deps.state
    runtime = deps.runtime
    ledger = derive_ledger(state, deps.intent)
    requirements = [*state.domain.requirements, *ledger.constraints.recommended]
    found = state.domain.spec_before_dispatch
    request = _stated_request(deps)
    return AgentDeps(
        site_id=runtime.site_id,
        user_id=runtime.user_id,
        strategy_session=runtime.strategy_session,
        tool_sources=recording_retrievals(one_toolset(runtime.tool_sources), deps),
        agent_state=AgentToolState(
            discovered_searches=dict(state.domain.discovered_searches),
            built_expressions=dict(state.domain.built_expressions),
            computed_comparisons=dict(state.domain.computed_comparisons),
            # The draft is a copy, so a pass that binds nothing leaves the
            # committed spec exactly as the turn found it.
            operational_spec_draft=(
                state.domain.operational_spec.model_copy(
                    deep=True, update={"unfinished": False}
                )
                if state.domain.operational_spec is not None
                else OperationalSpec(goal=framing_goal(state))
            ),
            organism_hints=organism_hints_from(requirements),
            named_combine=request.named_combine(),
            held_structure=None if found is None else found.structure,
            stated_operators=request.stated_operators(),
            read_operators=frozenset() if found is None else read_operators(found),
            stated_requirements=list(state.domain.requirements),
            held_group_scopes=dict(state.domain.group_scopes),
            created_gene_sets=deps.created_gene_sets,
            request_messages=state.researcher_messages(),
            offered_alternatives=list(state.domain.offered_alternatives),
            named_gene_ids=[] if deps.intent is None else named_ids(deps.intent),
            named_terms=list(state.domain.named_terms),
            wants_obsolete_terms=state.domain.wants_obsolete_terms,
            turn_counts=deps.turn_counts,
            offered_readings=offered_readings(state),
            refused_searches=state.turn_markers.refused_searches,
            unavailable_criteria=deps.unavailable_criteria,
        ),
        turn_markers=state.turn_markers,
        ledger_summary=ledger.render_summary(),
        cancel_event=runtime.cancel_event,
        memory_store=runtime.memory_store,
        retrieved_memories=deps.retrieved_memories,
        exchanges=list(state.domain.exchanges),
        conversation_id=state.conversation_id,
        db_session_factory=runtime.db_session_factory,
        user_prompt=state.request_the_thread_answers,
        intent=None if deps.intent is None else deps.intent.classification,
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
