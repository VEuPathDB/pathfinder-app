from __future__ import annotations

import pytest
from veupathdb.domain.parameters import NumberValue

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    CountValue,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    RequirementLink,
)
from strategist.domain.strategy.value_source import stating_requirement

_FITNESS = Constraint(
    id="r_fitness",
    kind=ConstraintKind.COUNT,
    requested_value="a fitness below -1",
    label="fitness",
    quote="a fitness below -1",
    source=ConstraintSource.USER_EXPLICIT,
    value=CountValue(feature="fitness score", op="<=", value=-1),
)


@pytest.mark.parametrize(("number", "stated"), [(-1.0, True), (1.0, False)])
def test_a_number_states_a_count_only_with_its_sign(
    number: float, stated: bool
) -> None:
    criterion = Criterion(
        id="c_fitness",
        text="fitness",
        search_name="GenesByPhenotypeScore",
        resolved_params={
            "max_score": BoundValue(value=NumberValue(value=number), source="chosen")
        },
        answers=[RequirementLink(requirement=_FITNESS.id, param="max_score")],
    )

    assert (stating_requirement(criterion, "max_score", [_FITNESS]) == _FITNESS) is (
        stated
    )
