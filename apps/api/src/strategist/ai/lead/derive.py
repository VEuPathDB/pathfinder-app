from __future__ import annotations

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.intent import UserIntent
from strategist.ai.lead.ledger import InvestigationLedger
from strategist.ai.lead.ledger_sections import (
    BuildSection,
    ConstraintSection,
    FrameSection,
    RecoveryKind,
    VerificationSection,
    assumption_constraints,
    unexpressed_constraints,
)
from strategist.ai.lead.phase_stop import PhaseStop
from strategist.domain.caveats import caveats_for
from strategist.domain.strategy.build_outcome import (
    BuildOutcome,
    StepPushFailure,
)
from strategist.domain.strategy.constraint_grounding import ground_against_spec
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintSource,
    ConstraintStatus,
    GroundedConstraint,
    merge_constraints,
    provisional_constraints,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.requirement_reports import numbered_requirements
from strategist.domain.strategy.stated_requirements import identified
from strategist.domain.unmet_requirements import unmet_requirement_ids

_TRANSIENT_MARKERS: frozenset[str] = frozenset(
    {
        "5xx",
        "503",
        "504",
        "502",
        "timeout",
        "timed out",
        "connection",
        "network",
    }
)
_VOCAB_MARKERS: frozenset[str] = frozenset(
    {
        "vocab",
        "validoptions",
        "valid options",
        "parameter",
        "param",
        "value",
    }
)
_SEARCH_INVALID_MARKERS: frozenset[str] = frozenset(
    {
        "unknown search",
        "invalid search",
        "search not found",
    }
)


def derive_ledger(
    state: PipelineState,
    intent: UserIntent | None,
    *,
    phase_stop: PhaseStop | None = None,
) -> InvestigationLedger:
    """Pure derivation of the Ledger from PipelineState + the latest intent.

    No I/O. The Lead calls this on every turn. Sub-agents do NOT call it -
    they receive scoped slices via typed work orders from the Lead.

    ``phase_stop`` is why the turn's last dispatch ended without a delta. It
    lives for one turn, so the caller holding it passes it in.
    """
    return InvestigationLedger(
        user_intent=intent,
        frame=FrameSection(
            spec=state.domain.operational_spec,
            spec_before_turn=state.domain.spec_before_turn,
            open_questions=state.domain.open_questions,
            organisms_asked=state.domain.organisms_asked(),
            named_readings=state.domain.named_readings,
            picked_readings=state.domain.picked_readings,
            site_set=state.domain.site_set,
        ),
        build=_derive_build_section(state),
        verification=_derive_verification_section(state),
        constraints=_derive_constraint_section(state, intent),
        declined_proposal=state.domain.declined_proposal,
        phase_stop=phase_stop,
        open_analysis=state.domain.open_eda_analysis,
    )


def _recorded(state: PipelineState) -> list[Constraint]:
    domain = state.domain
    return [*domain.requirements, *(r.constraint for r in domain.retired_requirements)]


def _restated(state: PipelineState, intent: UserIntent | None) -> list[Constraint]:
    return identified(intent.explicit_constraints if intent else [], _recorded(state))


def _thread_requirements(
    state: PipelineState, intent: UserIntent | None
) -> list[Constraint]:
    """Every requirement the thread has stated, this turn's included, each once."""
    found = {c.id: c for c in state.domain.requirements}
    for constraint in _restated(state, intent):
        found.setdefault(constraint.id, constraint)
    return list(found.values())


def _carried_requirements(
    state: PipelineState, intent: UserIntent | None
) -> list[Constraint]:
    """The thread's requirements that the latest message did not restate."""
    restated = {c.id for c in _restated(state, intent)}
    return [c for c in state.domain.requirements if c.id not in restated]


def _as_checked(grounded: GroundedConstraint, unmet: set[str]) -> GroundedConstraint:
    if grounded.status is not ConstraintStatus.GROUNDED:
        return grounded
    if grounded.constraint.id not in unmet:
        return grounded
    return grounded.model_copy(
        update={
            "status": ConstraintStatus.UNGROUNDABLE,
            "note": "a check of the strategy on the site failed it",
        }
    )


def _merged_requirements(
    state: PipelineState, intent: UserIntent | None, spec: OperationalSpec | None
) -> list[Constraint]:
    # A retired requirement stays retired whatever the spec still says of it.
    retired = {r.constraint.id for r in state.domain.retired_requirements}
    stated = identified(spec.constraints if spec else [], _recorded(state))
    provisional = [c for c in stated if c.id not in retired]
    requirements = _thread_requirements(state, intent)
    merged = merge_constraints(provisional, requirements)
    kept = {c.id for c in merged}
    merged.extend(c for c in requirements if c.id not in kept)
    return merged


def _unexpressed(
    state: PipelineState, spec: OperationalSpec | None
) -> list[GroundedConstraint]:
    retired = {r.constraint.id for r in state.domain.retired_requirements}
    grounded = unexpressed_constraints(spec)
    known = [*(spec.constraints if spec else []), *_recorded(state)]
    return [
        g.model_copy(update={"constraint": c})
        for g, c in zip(
            grounded, identified((g.constraint for g in grounded), known), strict=True
        )
        if c.id not in retired
    ]


def grounded_requirements(
    state: PipelineState,
    intent: UserIntent | None,
    spec: OperationalSpec | None,
) -> list[GroundedConstraint]:
    merged = _merged_requirements(state, intent, spec)
    if spec is None:
        return provisional_constraints(merged)
    held_open = {g.constraint.id for g in _unexpressed(state, spec)}
    return [
        g
        for g in ground_against_spec(merged, spec, marks=state.domain.data_marks)
        if g.constraint.id not in held_open
    ]


def unmet_requirements(
    state: PipelineState, intent: UserIntent | None, spec: OperationalSpec
) -> list[GroundedConstraint]:
    return [
        g
        for g in [
            *grounded_requirements(state, intent, spec),
            *_unexpressed(state, spec),
        ]
        if g.blocks
    ]


def _derive_constraint_section(
    state: PipelineState, intent: UserIntent | None
) -> ConstraintSection:
    spec = state.domain.operational_spec
    requirements = _thread_requirements(state, intent)
    recommended = list(state.domain.recommendations)
    composed = [
        c for c in requirements if c.source is not ConstraintSource.USER_EXPLICIT
    ]
    carried = _carried_requirements(state, intent)
    assumed = [*assumption_constraints(spec), *_unexpressed(state, spec)]
    numbers = {
        c.id: number
        for number, c in numbered_requirements(state.domain.requirements).items()
    }
    if not _merged_requirements(state, intent, spec):
        return ConstraintSection(
            grounded=assumed,
            recommended=recommended,
            carried=carried,
            composed=composed,
            numbers=numbers,
        )
    if spec is None:
        return ConstraintSection(
            grounded=grounded_requirements(state, intent, spec),
            recommended=recommended,
            carried=carried,
            composed=composed,
            numbers=numbers,
        )
    verdict = state.turn_verdict
    unmet = set() if verdict is None else set(unmet_requirement_ids(verdict.gaps))
    return ConstraintSection(
        grounded=[
            *(
                _as_checked(g, unmet)
                for g in grounded_requirements(state, intent, spec)
            ),
            *assumed,
        ],
        recommended=recommended,
        carried=carried,
        composed=composed,
        numbers=numbers,
    )


def _derive_build_section(state: PipelineState) -> BuildSection:
    outcome = state.domain.last_build_outcome
    if outcome is None:
        return BuildSection(stale_build=state.domain.stale_build)
    return BuildSection(
        outcome=outcome,
        stale_build=state.domain.stale_build,
        pushed_count=len(outcome.pushed_step_ids),
        failed_count=len(outcome.failed_steps),
        skipped_count=len(outcome.skipped_step_ids),
        zero_result_steps=list(outcome.zero_step_ids),
        needs_recovery=not outcome.fully_succeeded,
        recovery_kind=_recovery_kind(outcome),
    )


def _recovery_kind(outcome: BuildOutcome) -> RecoveryKind:
    """What a failed build needs next. A build that fully pushed needs nothing."""
    if outcome.fully_succeeded:
        return "none"
    classified = {_classify_failure(f) for f in outcome.failed_steps}
    if "transient_retry" in classified:
        return "transient_retry"
    if "search_replan" in classified:
        return "search_replan"
    if "param_replan" in classified:
        return "param_replan"
    return "user_clarify"


def _classify_failure(failure: StepPushFailure) -> RecoveryKind:
    err = failure.error.casefold()
    if any(marker in err for marker in _TRANSIENT_MARKERS):
        return "transient_retry"
    if any(marker in err for marker in _SEARCH_INVALID_MARKERS):
        return "search_replan"
    if any(marker in err for marker in _VOCAB_MARKERS):
        return "param_replan"
    return "user_clarify"


def _derive_verification_section(state: PipelineState) -> VerificationSection:
    digest = state.turn_verdict
    if digest is None:
        return VerificationSection()
    return VerificationSection(
        digest=digest,
        caveats=caveats_for(state.domain.operational_spec, digest.caveats),
    )
