"""Shared context for the Lead Agent's sub-agent dispatches.

The Lead's ``LeadDeps``, the per-phase model resolution and the budget the
dispatch runs under. The streaming engine lives in ``sub_agent_stream`` and
the tool wrappers in ``sub_agent_dispatch``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from assistant_core.capabilities.repetition_guard import ToolRepetitionGuard
from assistant_core.graph.turn_state import DurableDeferral, SubAgentApprovalPending
from assistant_core.memory.schemas import MemoryValue
from assistant_core.models.settings import build_model_settings
from assistant_core.platform.types import PaidBy
from pydantic_ai.usage import RunUsage, UsageLimits
from veupathdb_mcp.catalog import ResolveContext
from veupathdb_mcp.records import LinkReading

from strategist.ai.agents.execution import EXECUTION_MODEL, build_execution_agent
from strategist.ai.agents.frame import FRAME_MODEL, build_frame_agent
from strategist.ai.agents.roles import PhaseRole, StageRole
from strategist.ai.agents.shown_experiment import ShownExperiment
from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.agents.tool_vocabulary import build_tool_repetition_guard
from strategist.ai.agents.verification import (
    VERIFICATION_MODEL,
    build_verification_agent,
)
from strategist.ai.capabilities.metering import RunPricing
from strategist.ai.graph.runtime import AgentDeps, Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.lead.intent import UserIntent
from strategist.ai.lead.phase_stop import PhaseStop
from strategist.ai.scripted import scripted
from strategist.domain.strategy.constraints import Constraint, ConstraintKind
from strategist.domain.strategy.orthology import restate_copies
from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.site_set_reads import SiteSetReads
from strategist.domain.strategy.strategy_check import LackingCriteria
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.platform.model_keys import is_mock_deployment
from strategist.platform.refusals import RefusalBook
from strategist.platform.tiers import PhaseTierConfig, resolve_phase_tier_config
from strategist.services.strategies.measurements import TurnCounts

# Binding one criterion costs up to ten calls: find a search, read it, read its
# vocabularies (several reads on a vocabulary-heavy site), set the criterion.
# Reading the ledger and setting the structure are paid once for the pass.
CALLS_PER_CRITERION = 10
STRUCTURE_CALLS = 8
# A pass below the floor cannot recover from a single wrong search. The cap is
# what stops an overstated count from spending a whole turn.
MIN_PHASE_TOOL_CALLS = 40
MAX_PHASE_TOOL_CALLS = 160
_PHASE_TOKEN_LIMIT = 2_000_000


def phase_usage_limits(declared_criteria: int) -> UsageLimits:
    """The ceiling for one sub-agent pass over ``declared_criteria`` criteria."""
    wanted = declared_criteria * CALLS_PER_CRITERION + STRUCTURE_CALLS
    calls = max(MIN_PHASE_TOOL_CALLS, min(MAX_PHASE_TOOL_CALLS, wanted))
    return UsageLimits(
        request_limit=calls,
        tool_calls_limit=calls,
        total_tokens_limit=_PHASE_TOKEN_LIMIT,
    )


# A requirement of one of these kinds states a filter of its own, so it names a
# criterion. A comparator or a record type qualifies a criterion it shares with
# another requirement, so it names none.
CRITERION_SHAPED_KINDS = frozenset(
    {
        ConstraintKind.DATA_TYPE,
        ConstraintKind.ORGANISM,
        ConstraintKind.PERCENTILE,
        ConstraintKind.FOLD_CHANGE,
        ConstraintKind.STATISTICAL_THRESHOLD,
    },
)
# Evidence above the clamp buys nothing, so the floor stops where the ceiling is.
MAX_CRITERIA_FLOOR = MAX_PHASE_TOOL_CALLS // CALLS_PER_CRITERION


def _requirement_floor(requirements: Sequence[Constraint]) -> int:
    """How many criteria a set of requirements names, at least: one per label
    of a criterion-shaped kind. A held combination names the criteria that
    link it, which the spec it is read from already counts."""
    return len({c.label for c in requirements if c.kind in CRITERION_SHAPED_KINDS})


def criteria_floor(state: PipelineState) -> int:
    """The smallest criterion count the thread's own statements support.

    The spec the turn started from, the spec the thread holds and the stated
    requirements are all evidence of size. A pass runs at the largest of them
    however few criteria its caller declares.
    """
    domain = state.domain
    counts = [_requirement_floor(domain.requirements)]
    counts.extend(
        len(spec.criteria)
        for spec in (domain.spec_before_turn, domain.operational_spec)
        if spec is not None
    )
    return min(max(counts), MAX_CRITERIA_FLOOR)


# A dispatch builds its own agent, so the map holds factories. The model each
# factory bakes in is a constant, because a default-model read runs after every
# inner tool call and must not construct an agent.
BUILD_SUB_AGENT_BY_ROLE: dict[PhaseRole, Callable[[], Any]] = {
    "frame": build_frame_agent,
    "execution": build_execution_agent,
    "verification": build_verification_agent,
}

SUB_AGENT_MODEL_BY_ROLE: dict[PhaseRole, str] = {
    "frame": FRAME_MODEL,
    "execution": EXECUTION_MODEL,
    "verification": VERIFICATION_MODEL,
}

TOOL_TO_PHASE_ROLE: dict[str, PhaseRole] = {
    "frame_problem": "frame",
    "edit_strategy": "frame",
    "recover_failed_steps": "execution",
    "verify_strategy": "verification",
}

PendingApprovalPhase = Literal["frame", "build", "verification", "lead"]

# The phase name the wire carries for a sub-agent run. It names the phase the
# user sees, not the role that runs it, and one call id carries exactly one of
# these however many chunks report it.
WIRE_PHASE_BY_ROLE: dict[str, PendingApprovalPhase] = {
    "frame": "frame",
    "execution": "build",
    "verification": "verification",
}


def phase_default_model_id(role: PhaseRole) -> str:
    """The phase's model when the user pinned nothing: the configured
    ``(default_provider, default_tier)`` preset, else the model its factory
    bakes in."""
    cfg = _configured_tier_config(role)
    if cfg is not None:
        return cfg.model_id
    return SUB_AGENT_MODEL_BY_ROLE[role]


def _configured_tier_config(role: PhaseRole) -> PhaseTierConfig | None:
    settings = get_settings()
    return resolve_phase_tier_config(
        STRATEGIST_ASSISTANT_ID,
        settings.default_provider,
        settings.default_tier,
        role,
    )


def sub_agent_model_id(tool_name: str) -> str:
    """Model id for a sub-agent tool name. ``build_strategy`` is declarative
    (no LLM); everything else maps to the underlying phase agent's model.
    """
    if tool_name == "build_strategy":
        return "declarative:no-llm"
    role = TOOL_TO_PHASE_ROLE.get(tool_name)
    if role is None:
        return ""
    return phase_default_model_id(role)


def phase_model_id(runtime: Context, role: PhaseRole) -> str:
    """The catalog model one phase runs on: the user pick, else its default.

    The mock model belongs to no catalog entry, so a mock deployment names none.
    """
    if is_mock_deployment():
        return ""
    return runtime.phase_models.get(role) or phase_default_model_id(role)


def phase_override_kwargs(
    runtime: Context,
    role: PhaseRole,
) -> dict[str, Any]:
    """Resolve the model and the provider settings for a phase run.

    The model is the user pick, else the phase default. Settings always
    accompany it, because caching is provider specific.
    """
    if is_mock_deployment():
        return {"model": scripted().model()}
    effective_model = phase_model_id(runtime, role)
    tier_cfg = _configured_tier_config(role)
    effort = runtime.phase_reasoning.get(role) or (
        tier_cfg.reasoning_effort if tier_cfg is not None else None
    )
    return {
        "model": effective_model,
        "model_settings": build_model_settings(effective_model, thinking=effort),
    }


@dataclass(frozen=True)
class UnansweredStage:
    """The stage whose model produced no part of an answer, and that model."""

    role: StageRole
    model_id: str


@dataclass(frozen=True)
class SubAgentCallUsage:
    """What one dispatch spent, summed over every pass it ran.

    A dispatch runs more than one pass when a stopped pass continues under the
    same tool call id, and the thread reads one number for the dispatch.
    """

    tokens: int = 0
    cost: Decimal = Decimal(0)

    def plus(self, tokens: int, cost: Decimal) -> SubAgentCallUsage:
        return SubAgentCallUsage(tokens=self.tokens + tokens, cost=self.cost + cost)


@dataclass
class SubAgentRunUsage:
    """Usage from one pass of a sub-agent dispatch.

    Each phase can run a different model, so the cost uses the sub-agent's
    own model pricing, not the Lead's, and names the key that paid for it.
    """

    usage: RunUsage
    pricing: RunPricing
    parent_tool_call_id: str
    paid_by: PaidBy


@dataclass(frozen=True)
class SubAgentDurablePark:
    """A sub-agent run parked on durable calls, under the dispatch that ran it.

    ``deferrals`` is keyed by the tool call each worker task answers.
    """

    pending: SubAgentApprovalPending
    deferrals: dict[str, DurableDeferral]


@dataclass
class LeadDeps:
    """The Lead Agent's runtime context.

    Mutates ``state`` in place as sub-agent tools run; the Lead's node
    turns the final ``state`` into a langgraph state delta at turn end.
    """

    state: PipelineState
    intent: UserIntent | None
    runtime: Context
    retrieved_memories: list[MemoryValue]
    record_sub_agent_usage: Callable[[SubAgentRunUsage], None] = field(
        default=lambda _u: None,
    )
    # What each dispatch has spent so far, keyed by its tool call id. The
    # Lead's node owns the mapping and a continued pass reads its baseline.
    sub_agent_usage_by_call: dict[str, SubAgentCallUsage] = field(
        default_factory=dict,
    )
    tool_repetition_guard: ToolRepetitionGuard = field(
        default_factory=build_tool_repetition_guard,
    )
    # Suspended sub-agent runs, keyed by the dispatch tool call that stopped at
    # an approval. The Lead's node checkpoints the run the answer re-enters.
    pending_sub_agent_approvals: dict[str, SubAgentApprovalPending] = field(
        default_factory=dict,
    )
    # Durable calls the Lead's own tools handed to a worker, keyed by the tool
    # call each worker task answers.
    durable_deferrals: dict[str, DurableDeferral] = field(default_factory=dict)
    # Suspended sub-agent runs whose parked calls a worker answers, keyed by
    # the dispatch tool call that holds the run.
    pending_sub_agent_durables: dict[str, SubAgentDurablePark] = field(
        default_factory=dict,
    )
    # A FRAME pass that claimed a ready spec over an empty draft is refused
    # once. The next one is reported to the Lead rather than retried again.
    empty_frame_reported: bool = False
    # Why the last dispatch ended without a delta, cleared when the next one
    # starts. The Lead reads it through the ledger.
    last_phase_stop: PhaseStop | None = None
    # The stage whose model answered nothing before a dispatch raised. The
    # turn's reply names it when the run ends without one.
    unanswered_stage: UnansweredStage | None = None
    # A budget stop that bound something is dispatched again once per turn.
    frame_retried_after_stop: bool = False
    verify_retried_after_stop: bool = False
    # The workbench gene sets this turn created. Every agent of the turn writes
    # into this one list, and the Lead's node folds it into the domain.
    created_gene_sets: list[CreatedGeneSet] = field(default_factory=list)
    # The counts every pass of the turn reads for other readings of a value.
    turn_counts: TurnCounts = field(default_factory=TurnCounts)
    refused_tally_columns: dict[int, set[str]] = field(default_factory=dict)
    # The pages the message links to, read once before the turn's agent runs.
    linked_pages: list[LinkReading] = field(default_factory=list)
    shown_experiments: dict[str, ShownExperiment] = field(default_factory=dict)
    unavailable_criteria: LackingCriteria = field(default_factory=LackingCriteria)

    def __post_init__(self) -> None:
        if (
            self.runtime.build_agent == "single"
            and self.state.domain.operational_spec is not None
        ):
            msg = "A single-agent conversation holds no operational spec"
            raise ValueError(msg)

    @property
    def conversation_id(self) -> UUID | None:
        """The thread this turn belongs to, as the turn state holds it."""
        return self.state.conversation_id

    @property
    def user_id(self) -> UUID | None:
        """The account this turn acts as."""
        return self.runtime.user_id

    @property
    def site_id(self) -> str:
        """The site this turn acts on."""
        return self.runtime.site_id

    def resolving(self) -> ResolveContext:
        return ResolveContext(
            site_id=self.site_id, message="\n".join(self.state.researcher_messages())
        )

    @property
    def refusal_book(self) -> RefusalBook:
        return self.state.turn_markers.refusal_book

    @property
    def turn_markers(self) -> TurnMarkers:
        """What this turn has done so far, which every sub-agent shares."""
        return self.state.turn_markers

    @property
    def strategy_session(self) -> StrategySession:
        """The strategy this thread holds, as the turn's runtime loaded it."""
        return self.runtime.strategy_session

    @property
    def build_unverified(self) -> bool:
        parked = [
            *self.pending_sub_agent_approvals.values(),
            *(park.pending for park in self.pending_sub_agent_durables.values()),
        ]
        checking = any(pending.role == "verification" for pending in parked)
        return self.state.turn_markers.build_unverified and not checking

    @property
    def step_count(self) -> int:
        """How many steps the strategy of this thread holds now."""
        graph = self.runtime.strategy_session.get_graph(None)
        return 0 if graph is None else len(graph.steps)


def apply_agent_state(deps: LeadDeps, agent_deps: AgentDeps) -> None:
    deps.state.domain.discovered_searches = dict(
        agent_deps.agent_state.discovered_searches,
    )
    deps.state.domain.built_expressions = dict(agent_deps.agent_state.built_expressions)
    deps.state.domain.site_set = deps.state.domain.site_set.with_reads(
        SiteSetReads.of(agent_deps.agent_state.infos_read_this_pass).by_search
    )
    deps.state.domain.orthology_reach = agent_deps.agent_state.orthology_reach
    comparisons = agent_deps.agent_state.computed_comparisons
    deps.state.domain.computed_comparisons = dict(comparisons)
    deps.state.domain.record_statistics(held.fact() for held in comparisons.values())
    draft = agent_deps.agent_state.operational_spec_draft
    if draft.criteria or draft.dropped:
        deps.state.domain.operational_spec = restate_copies(draft)
