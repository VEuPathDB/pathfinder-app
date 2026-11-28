"""How the Lead hands one dispatch to a sub-agent.

The deps the sub-agent runs under, the Lead call the dispatch belongs to, and
the two ways a dispatch ends before it returns a delta.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NoReturn

from assistant_core.capabilities.refused_calls import CallRefused
from pydantic_ai import RunContext
from pydantic_ai.exceptions import CallDeferred, ModelRetry
from pydantic_ai.models import Model
from pydantic_ai.usage import RunUsage

from strategist.ai.agents.state import AgentToolState
from strategist.ai.capabilities.metering import RunPricing
from strategist.ai.graph.runtime import AgentDeps, one_toolset
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.derive import derive_ledger
from strategist.ai.lead.edit_messages import EditMessage
from strategist.ai.lead.intent import named_ids
from strategist.ai.lead.retrieval_toolset import recording_retrievals
from strategist.ai.lead.sub_agent_stream import SubAgentApprovalWait, SubAgentResume
from strategist.ai.lead.sub_agent_tools import (
    LeadDeps,
    SubAgentDurablePark,
    SubAgentRunUsage,
)
from strategist.domain.message_reading import StatedRequest
from strategist.domain.refusal import Problems
from strategist.domain.strategy.constraints import (
    organism_hints_from,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.operator_reading import read_operators
from strategist.domain.strategy.reading_plan import picked_plan_text
from strategist.domain.strategy.readings import ReadValues
from strategist.domain.strategy.spec_diff import SpecDiff, diff_specs
from strategist.domain.strategy.spec_reconciliation import (
    spec_without_pending_analyses,
)
from strategist.platform.model_keys import turn_paid_by
from strategist.platform.refusals import ProblemsRefusal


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


def message_asks(deps: LeadDeps) -> list[str]:
    """The parts of this turn's message the Lead answers; none is a requirement."""
    if deps.intent is None:
        return []
    return list(deps.intent.asks)


def _stated_request(deps: LeadDeps) -> StatedRequest:
    intent = deps.intent
    if intent is None or intent.request is None:
        return StatedRequest()
    return intent.request


def edit_message(deps: LeadDeps) -> EditMessage:
    """The message this turn's edit pass answers."""
    return EditMessage(
        prompt=deps.state.user_prompt,
        asks=tuple(message_asks(deps)),
        answer=deps.state.turn_markers.answered,
        named=_stated_request(deps).named_combine(),
    )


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


def _meter(deps: LeadDeps, call_id: str) -> Callable[[RunUsage, Model], None]:
    def meter(usage: RunUsage, model: Model) -> None:
        pricing = RunPricing.of(model)
        deps.record_sub_agent_usage(
            SubAgentRunUsage(
                usage=usage,
                model_name=pricing.model_name,
                provider_name=pricing.provider_name,
                provider_url=pricing.provider_url,
                parent_tool_call_id=call_id,
                paid_by=turn_paid_by(model.model_id),
                billed=True,
            )
        )

    return meter


def agent_deps_for(deps: LeadDeps, *, call_id: str) -> AgentDeps:
    state = deps.state
    runtime = deps.runtime
    ledger = derive_ledger(state, deps.intent, phase_stop=deps.last_phase_stop)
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
        meter=_meter(deps, call_id),
    )


def inner_context(ctx: RunContext[LeadDeps]) -> RunContext[AgentDeps]:
    """The Lead's context, narrowed to the deps a standalone tool takes.

    It is the same run: the usage it counts against and the budget that run
    enforces are the outer ones.
    """
    return RunContext(
        deps=agent_deps_for(ctx.deps, call_id=ctx.tool_call_id or ""),
        model=ctx.model,
        usage=ctx.usage,
        usage_limits=ctx.usage_limits,
        tool_call_id=ctx.tool_call_id,
    )


def dispatch_call_id(ctx: RunContext[LeadDeps]) -> str:
    """The Lead's tool_call_id for the active sub-agent dispatch.
    Always present when invoked through the Lead's toolset; defensively
    returns an empty string if missing so we never crash on telemetry."""
    return ctx.tool_call_id or ""


def defer_dispatch(
    deps: LeadDeps,
    tool_call_id: str,
    wait: SubAgentApprovalWait,
) -> NoReturn:
    """End the Lead's run deferred so the sub-agent's parked call is answered.

    The dispatch call carries the suspended run, so the answer re-enters it
    whether the user or the worker produced it.
    """
    if wait.durable:
        deps.pending_sub_agent_durables[tool_call_id] = SubAgentDurablePark(
            pending=wait.pending,
            deferrals=dict(wait.durable),
        )
    else:
        deps.pending_sub_agent_approvals[tool_call_id] = wait.pending
    raise CallDeferred


def record_the_spec_the_dispatch_found(
    deps: LeadDeps, *, resume: SubAgentResume | None
) -> None:
    """Record the committed spec this dispatch plans and restores against.

    A resumed dispatch keeps the record it parked with, so the answer to a
    question is measured against the spec the parked pass started from. The
    turn's own refresh has already brought that record to the live strategy.
    """
    if resume is not None:
        return
    found = deps.state.domain.operational_spec
    deps.state.domain.spec_before_dispatch = (
        None if found is None else found.model_copy(deep=True)
    )


def the_edit_the_strategy_owes(
    state: PipelineState, found: OperationalSpec
) -> tuple[OperationalSpec, SpecDiff]:
    """The spec the strategy answers to, and what ``found`` states beyond it.

    A criterion an earlier pass framed and never pushed is the edit's to build,
    so every pass of the edit is shown it. A criterion waiting for its analysis
    is the EDA tools' to build, so no push carries it.
    """
    answered = state.domain.answered_spec or found
    return answered, diff_specs(
        spec_without_pending_analyses(answered),
        spec_without_pending_analyses(found),
        sets_the_site=state.domain.site_set.sets_the_site,
    )


def refuse_and_restore(deps: LeadDeps, message: str) -> NoReturn:
    """Reject the pass and put back the spec the dispatch found.

    The sub-agent writes into the shared spec as it goes, so a refusal that
    left the draft in place would show the retry a workspace missing the very
    criterion it has to preserve.
    """
    _restore_the_found_spec(deps)
    raise ModelRetry(message)


def refuse_problems_and_restore(deps: LeadDeps, problems: Problems) -> NoReturn:
    _restore_the_found_spec(deps)
    raise ProblemsRefusal(problems, closing="Nothing was written.")


def refuse_without_retry(deps: LeadDeps, message: str) -> NoReturn:
    """Fail the call for good and put back the spec the dispatch found."""
    _restore_the_found_spec(deps)
    raise CallRefused(message)


def _restore_the_found_spec(deps: LeadDeps) -> None:
    before = deps.state.domain.spec_before_dispatch
    deps.state.domain.operational_spec = (
        None if before is None else before.model_copy(deep=True)
    )
