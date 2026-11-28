"""The four sections an investigation ledger is built from."""

from __future__ import annotations

from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import Field
from veupathdb_mcp.catalog import contrast_role_of, is_direction_param

from strategist.ai.graph.state import VerificationDigest
from strategist.domain.caveats import Caveat, WordGap
from strategist.domain.strategy.build_blocker import (
    BuildBlocker,
    build_blocker,
    readiness_lines,
    waits_on_an_answer,
)
from strategist.domain.strategy.build_outcome import BuildOutcome, NodeResult
from strategist.domain.strategy.chosen_reading import ChosenReading
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    GroundedConstraint,
)
from strategist.domain.strategy.expression_handles import stated_text
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OpenSlot,
    OperationalSpec,
    StructureNode,
)
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.reading_choices import reading_choice_lines
from strategist.domain.strategy.site_set_reads import SiteSetReads
from strategist.domain.strategy.spec_diff import SpecDiff, diff_specs
from strategist.domain.strategy.staleness import StaleBuild
from strategist.domain.strategy.step_settings_text import colocation_text
from strategist.domain.strategy.value_binding import plain_value

RecoveryKind = Literal[
    "none",
    "transient_retry",
    "param_replan",
    "search_replan",
    "user_clarify",
]
SubAgentName = Literal[
    "frame",
    "build",
    "execute_recovery",
    "verify",
    "validate",
    "research",
]


class ContrastSummary(CamelModel):
    """Which way a differential criterion points.

    WDK computes fold change as comparator against reference. A swap of the two
    inverts the biology and still returns a plausible gene set.
    """

    criterion_id: str
    comparator: str | None = None
    reference: str | None = None
    direction: str | None = None

    @computed
    def summary(self) -> str:
        subject = self.comparator or "(unset)"
        baseline = self.reference or "(unset)"
        lead = f"{self.direction} in " if self.direction else ""
        return f"{lead}{subject} vs {baseline}"


def _contrast_for(crit: Criterion) -> ContrastSummary | None:
    comparator: str | None = None
    reference: str | None = None
    direction: str | None = None
    for name, value in crit.param_values.items():
        role = contrast_role_of(name)
        if role == "comparison":
            comparator = plain_value(value)
        elif role == "reference":
            reference = plain_value(value)
        elif is_direction_param(name):
            direction = plain_value(value)
    if comparator is None and reference is None:
        return None
    return ContrastSummary(
        criterion_id=crit.id,
        comparator=comparator,
        reference=reference,
        direction=direction,
    )


def render_structure(node: StructureNode, spec: OperationalSpec) -> str:
    by_id = {c.id: c for c in spec.criteria}
    if node.kind in {"leaf", "transform"}:
        crit = by_id.get(node.named_criterion)
        name = crit.search_name if crit and crit.search_name else node.named_criterion
        if node.kind == "transform":
            return f"{name}({render_structure(node.inputs[0], spec)})"
        return name
    if node.kind == "copy":
        return f"COPY {render_structure(node.inputs[0], spec)}"
    op = node.combine_operator.value
    inner = f" {op} ".join(render_structure(child, spec) for child in node.inputs)
    if (region := node.region()) is not None:
        inner = f"{inner}; {colocation_text(region)}"
    return f"({inner})"


class FrameSection(CamelModel):
    """The OperationalSpec the FRAME phase produced.

    It holds criteria bound to WDK searches with resolved params and a
    combine structure.
    """

    spec: OperationalSpec | None = None
    # The spec the turn started from. It stays off the wire: the comparison is
    # what a reader needs, and a second whole spec per chunk is not.
    spec_before_turn: OperationalSpec | None = Field(default=None, exclude=True)
    open_questions: list[OpenQuestion] = Field(default_factory=list, exclude=True)
    organisms_asked: list[str] = Field(default_factory=list, exclude=True)
    named_readings: list[ChosenReading] = Field(default_factory=list, exclude=True)
    picked_readings: list[str] = Field(default_factory=list, exclude=True)
    site_set: SiteSetReads = Field(default_factory=SiteSetReads, exclude=True)

    @computed
    def present(self) -> bool:
        return self.spec is not None

    def reading_lines(self) -> list[str]:
        criteria = [] if self.spec is None else self.spec.criteria
        return reading_choice_lines(criteria, self.named_readings, self.picked_readings)

    def spec_diff(self) -> SpecDiff | None:
        """What this turn did to the spec it started from, or None on a fresh
        turn. Every claim that a criterion was preserved is read from here."""
        before = self.spec_before_turn
        if self.spec is None or before is None or not before.criteria:
            return None
        return diff_specs(before, self.spec, sets_the_site=self.site_set.sets_the_site)

    @computed
    def diff(self) -> SpecDiff | None:
        return self.spec_diff()

    @computed
    def criteria_count(self) -> int:
        return len(self.spec.criteria) if self.spec else 0

    @computed
    def bound_count(self) -> int:
        return sum(1 for c in self.spec.criteria if c.bound) if self.spec else 0

    def open_slots(self) -> list[OpenSlot]:
        """Every value the spec leaves for the user: its own slots and each
        criterion's."""
        if self.spec is None:
            return []
        return [
            *self.spec.open_slots,
            *(slot for c in self.spec.criteria for slot in c.open_params),
        ]

    @computed
    def open_slot_count(self) -> int:
        return len(self.open_slots())

    @computed
    def dropped_count(self) -> int:
        return len(self.spec.dropped) if self.spec else 0

    def build_blocker(self) -> BuildBlocker | None:
        return build_blocker(self.spec, self.open_questions, self.organisms_asked)

    @computed
    def ready_to_build(self) -> bool:
        return self.build_blocker() is None

    def readiness_lines(self) -> list[str]:
        return readiness_lines(self.build_blocker())

    @computed
    def needs_user(self) -> bool:
        return waits_on_an_answer(self.build_blocker())

    @computed
    def contrasts(self) -> list[ContrastSummary]:
        """One entry per criterion that contrasts two sample groups."""
        if self.spec is None:
            return []
        found = (_contrast_for(c) for c in self.spec.criteria)
        return [c for c in found if c is not None]

    @computed
    def structure_render(self) -> str | None:
        """Compact combine-tree string for the UI."""
        if self.spec is None or self.spec.structure is None:
            return None
        return render_structure(self.spec.structure.root, self.spec)


class BuildSection(CamelModel):
    outcome: BuildOutcome | None = None
    # Set when a live read shows the strategy changed since this build.
    stale_build: StaleBuild | None = None
    pushed_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    zero_result_steps: list[str] = Field(default_factory=list)
    needs_recovery: bool = False
    recovery_kind: RecoveryKind = "none"

    def is_clean(self) -> bool:
        """A build ran and every step it named reached VEuPathDB non-empty."""
        return (
            self.outcome is not None
            and self.outcome.not_read is None
            and self.failed_count == 0
            and self.skipped_count == 0
            and not self.zero_result_steps
        )

    @computed
    def succeeded(self) -> bool:
        return self.is_clean()

    @computed
    def node_results(self) -> list[NodeResult]:
        """Per-node build detail for the UI."""
        return list(self.outcome.node_results) if self.outcome else []

    @computed
    def wdk_strategy_id(self) -> int | None:
        return self.outcome.wdk_strategy_id if self.outcome else None


class VerificationSection(CamelModel):
    digest: VerificationDigest | None = None
    # The digest's caveats, then each value of the spec that narrows its step.
    # Empty while no check has run.
    caveats: list[Caveat] = Field(default_factory=list)

    @computed
    def complete(self) -> bool:
        return self.digest is not None

    @computed
    def successful(self) -> bool:
        return self.digest is not None and self.digest.passed

    @property
    def not_checked(self) -> bool:
        return self.digest is not None and self.digest.not_checked

    @property
    def pending_checks(self) -> list[str]:
        """The steps a passing check could not read, empty after an objection."""
        digest = self.digest
        return [] if digest is None or not digest.success else digest.pending_checks


def assumption_constraints(spec: OperationalSpec | None) -> list[GroundedConstraint]:
    """The criteria's chosen values, as constraints the user can override.

    A chosen value is what the model set where the request said nothing, so it
    is grounded by construction and never blocks.
    """
    if spec is None:
        return []
    return [
        GroundedConstraint(
            constraint=Constraint(
                kind=ConstraintKind.UNTYPED,
                requested_value=stated_text(name, chosen.value),
                label=name,
                source=ConstraintSource.ASSUMED,
                hard=False,
            ),
            status=ConstraintStatus.GROUNDED,
            realized_value=stated_text(name, chosen.value),
            note=chosen.basis,
        )
        for criterion in spec.criteria
        for name, chosen in criterion.set_by("chosen").items()
    ]


def unexpressed_constraints(spec: OperationalSpec | None) -> list[GroundedConstraint]:
    """The requirements a drop holds open that no criterion of the spec links.

    Each stands unmet and blocks until a criterion links it.
    """
    if spec is None:
        return []
    return [
        GroundedConstraint(
            constraint=text.requirement,
            status=ConstraintStatus.UNGROUNDABLE,
            note=text.why,
        )
        for text in spec.unexpressed()
    ]


def unexpressed_gaps(spec: OperationalSpec | None) -> list[WordGap]:
    """Every requirement a drop holds open that no criterion of the spec links."""
    if spec is None:
        return []
    return [
        WordGap(word=text.word, requirement=text.requirement.id)
        for text in spec.unexpressed()
    ]


def _numbered(number: str) -> str:
    return f"{number}: " if number else ""


# How many requirements the pinned summary prints before it counts the rest.
_STATED_WINDOW = 20


def _windowed(lines: list[str], *, how: str) -> list[str]:
    """The most recent lines, with a count of the ones left out and how they came."""
    elided = max(0, len(lines) - _STATED_WINDOW)
    if not elided:
        return lines
    return [f"- ({elided} more {how} earlier)", *lines[elided:]]


class ConstraintSection(CamelModel):
    grounded: list[GroundedConstraint] = Field(default_factory=list)
    # Values the assistant recommended that the latest message leaves standing.
    # They stay off the wire: the reply that offered them is what a reader has.
    recommended: list[Constraint] = Field(default_factory=list, exclude=True)
    # The requirements an earlier message stated. Off the wire: the render is
    # what marks them, and the constraint itself is already carried above.
    carried: list[Constraint] = Field(default_factory=list, exclude=True)
    # The requirements the thread captured that the user did not state. Off the
    # wire for the same reason: they are already in ``grounded``.
    composed: list[Constraint] = Field(default_factory=list, exclude=True)
    numbers: dict[str, str] = Field(default_factory=dict, exclude=True)

    def render_recommended(self) -> list[str]:
        """One line per recommendation the user has not replaced."""
        return [
            f"- {c.label} ({c.kind}): {c.requested_value!r}" for c in self.recommended
        ]

    def render_composed(self) -> list[str]:
        """One line per requirement the thread captured for the user."""
        return _windowed(
            [f"- {c.label} ({c.kind}): {c.requested_value!r}" for c in self.composed],
            how="captured",
        )

    def render_stated(self) -> list[str]:
        """One line per requirement the user stated, newest last.

        A requirement an earlier message stated says so. The pinned summary is
        bounded, so a long thread shows the most recent window and counts the
        rest.
        """
        stated = [
            g
            for g in self.grounded
            if g.constraint.source is ConstraintSource.USER_EXPLICIT
        ]
        carried = {c.id for c in self.carried}
        return _windowed(
            [
                f"- {_numbered(self.numbers.get(g.constraint.id, ''))}"
                f"{g.constraint.label} ({g.constraint.kind}): "
                f"{g.constraint.requested_value!r} -> {g.status.shown}"
                + (" (from an earlier message)" if g.constraint.id in carried else "")
                + f"; id {g.constraint.id}"
                for g in stated
            ],
            how="stated",
        )

    @computed
    def unmet_count(self) -> int:
        return sum(1 for g in self.grounded if g.blocks)

    @computed
    def blocking(self) -> bool:
        return any(g.blocks for g in self.grounded)
