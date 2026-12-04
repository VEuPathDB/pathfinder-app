"""A requirement the researcher withdrew or replaced yields no gap, by its id."""

from __future__ import annotations

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    GroundedConstraint,
    OpenLifecycle,
)


def _requirement(value: str) -> Constraint:
    return Constraint(
        kind=ConstraintKind.UNTYPED,
        requested_value=value,
        label=value,
        source=ConstraintSource.USER_EXPLICIT,
    )


_EXPORTED = _requirement("exported")
_SECRETED = _requirement("secreted")


def test_a_lifecycle_defaults_to_open() -> None:
    grounded = GroundedConstraint(
        constraint=Constraint(
            kind=ConstraintKind.UNTYPED, requested_value="x", label="x"
        ),
        status=ConstraintStatus.PROVISIONAL,
    )

    assert (grounded.lifecycle, grounded.retired) == (OpenLifecycle(), False)
