from __future__ import annotations

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    TextValue,
)


def phrase_requirement(phrase: str, *, exact: bool = True) -> Constraint:
    return Constraint(
        kind=ConstraintKind.TEXT,
        label="text",
        requested_value=phrase,
        source=ConstraintSource.USER_EXPLICIT,
        quote=phrase,
        value=TextValue(phrase=phrase, exact=exact),
    )
