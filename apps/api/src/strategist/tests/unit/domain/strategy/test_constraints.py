"""What a constraint claims, when it blocks, and how two statements merge."""

from __future__ import annotations

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    GroundedConstraint,
)


def _data_type(
    value: str,
    source: ConstraintSource = ConstraintSource.ASSUMED,
    *,
    hard: bool = True,
) -> Constraint:
    return Constraint(
        kind=ConstraintKind.DATA_TYPE,
        requested_value=value,
        source=source,
        label="data type",
        hard=hard,
    )


def _combination(value: str) -> Constraint:
    return Constraint(
        kind=ConstraintKind.COMBINATION,
        requested_value=value,
        label="how the evidence combines",
        source=ConstraintSource.USER_EXPLICIT,
    )


def test_constraint_defaults_to_assumed() -> None:
    constraint = Constraint(
        kind=ConstraintKind.DATA_TYPE, requested_value="RNA-Seq", label="data type"
    )

    assert constraint.source is ConstraintSource.ASSUMED


def test_blocking_only_for_user_explicit_unmet() -> None:
    explicit = _data_type("RNA-Seq", ConstraintSource.USER_EXPLICIT)
    assumed = explicit.model_copy(update={"source": ConstraintSource.ASSUMED})

    verdicts = [
        (
            GroundedConstraint(
                constraint=explicit, status=ConstraintStatus.UNGROUNDABLE, note="x"
            )
        ).blocks,
        (
            GroundedConstraint(
                constraint=explicit,
                status=ConstraintStatus.SUBSTITUTED,
                realized_value="microarray",
                note="x",
            )
        ).blocks,
        (
            GroundedConstraint(
                constraint=explicit,
                status=ConstraintStatus.GROUNDED,
                realized_value="RNA-Seq",
            )
        ).blocks,
        (
            GroundedConstraint(
                constraint=assumed, status=ConstraintStatus.UNGROUNDABLE, note="x"
            )
        ).blocks,
    ]

    assert verdicts == [True, True, False, False]


def test_soft_user_explicit_constraint_does_not_block() -> None:
    soft = _data_type(
        "RNA-Seq preferred, microarray fallback ok",
        ConstraintSource.USER_EXPLICIT,
        hard=False,
    )
    substituted = GroundedConstraint(
        constraint=soft,
        status=ConstraintStatus.SUBSTITUTED,
        realized_value="microarray",
    )

    assert substituted.blocks is False
