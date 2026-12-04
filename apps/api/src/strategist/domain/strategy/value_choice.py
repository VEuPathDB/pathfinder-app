from __future__ import annotations

from collections.abc import Sequence

from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
)
from strategist.domain.strategy.value_source import stating_requirement


def _stated_ids(
    criteria: Sequence[Criterion], requirements: Sequence[Constraint]
) -> frozenset[str]:
    return frozenset(
        c.id
        for k in criteria
        for name in k.resolved_params
        if (c := stating_requirement(k, name, requirements)) is not None
    )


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
