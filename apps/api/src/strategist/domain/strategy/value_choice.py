from __future__ import annotations

from collections.abc import Sequence

from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
)
from strategist.domain.strategy.stated_source import NamedChoice
from strategist.domain.strategy.value_source import stated_source, stating_requirement


def with_choice(
    held: BoundValue,
    stated_by: Constraint | None,
    requirements: Sequence[Constraint],
    offered: Sequence[str],
    reason: str,
) -> BoundValue:
    if held.source != "stated" or stated_by is None or not stated_by.quote:
        return held
    span = next((q for q in offered if stated_by.quote in q), None)
    if span is None:
        return held
    entries = tuple(c.id for c in requirements if c.quote and c.quote in span)
    if entries == (stated_by.id,):
        return held
    own = stated_source(held.basis, held.taxon)
    choice = NamedChoice(entries=entries, own=own, reason=reason)
    return held.model_copy(update={"choice": choice})


def _stated_ids(
    criteria: Sequence[Criterion], requirements: Sequence[Constraint]
) -> frozenset[str]:
    return frozenset(
        c.id
        for k in criteria
        for name in k.resolved_params
        if (c := stating_requirement(k, name, requirements)) is not None
    )


def choices_judged(
    spec: OperationalSpec, criterion: Criterion, requirements: Sequence[Constraint]
) -> dict[str, BoundValue]:
    beside = [c for c in spec.criteria if c.id != criterion.id]
    stated = _stated_ids([*beside, criterion], requirements)
    return {
        name: held.judged(stated) for name, held in criterion.resolved_params.items()
    }


def spec_judged(
    spec: OperationalSpec, requirements: Sequence[Constraint]
) -> OperationalSpec:
    stated = _stated_ids(spec.criteria, requirements)
    return spec.model_copy(
        update={
            "criteria": [
                c.model_copy(
                    update={
                        "resolved_params": {
                            name: held.judged(stated)
                            for name, held in c.resolved_params.items()
                        }
                    }
                )
                for c in spec.criteria
            ]
        }
    )
