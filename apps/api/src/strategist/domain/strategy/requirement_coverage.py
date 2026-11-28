"""The stated requirements no step of a spec meets."""

from __future__ import annotations

from collections.abc import Sequence

from strategist.domain.refusal import Check, Problem, Problems, RefusalKey
from strategist.domain.strategy.constraints import Constraint, GroundedConstraint
from strategist.domain.strategy.requirement_reports import numbered_requirements


def requirements_no_step_meets(
    unmet: Sequence[GroundedConstraint], requirements: Sequence[Constraint]
) -> Problems:
    """One problem for each unmet requirement, under the number ``requirements``
    gives it, else under its own id."""
    numbered = {c.id: n for n, c in numbered_requirements(requirements).items()}
    return Problems(
        found=tuple(
            Problem(
                key=RefusalKey(
                    check=Check.UNMET_REQUIREMENT,
                    criterion=numbered.get(g.constraint.id, g.constraint.id),
                ),
                sentence=(
                    f"The requirement '{g.constraint.requested_value}' is not met by "
                    f"any step: {g.note}."
                ),
            )
            for g in unmet
        )
    )


__all__ = ["requirements_no_step_meets"]
