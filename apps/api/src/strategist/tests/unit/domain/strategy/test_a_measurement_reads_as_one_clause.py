"""Each measurement a criterion holds reads as one clause, by the parameter's
display name, with the count at the bound value beside the other reading's."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue

from strategist.domain.strategy.measurement_clauses import (
    counted_clauses,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
    ValueSource,
)


def _criterion(
    name: str,
    value: str,
    source: ValueSource,
    measurement: Measurement,
    result_count: int | None,
    display: str,
) -> Criterion:
    return Criterion(
        id="c1",
        text="text",
        resolved_params={
            name: BoundValue(value=StringValue(value=value), source=source)
        },
        param_display_names={name: display},
        measurements=[measurement],
        result_count=result_count,
    )


# The N. fowleri peptidase bind: 50 of 66 Pfam ids, 148 genes; all 66: 162.


def test_a_value_its_count_measures_is_never_shown_as_not_measurable() -> None:
    """giardiadb: the organism tree pick, counted at all 18 of its options."""
    measured = [
        Measurement(
            kind="loosest_bound",
            param="organism",
            count=47060,
            reading="all 18 options",
        ),
        Measurement(
            kind="not_measurable",
            param="organism",
            reading=(
                "options not taken: not applicable, since a parent term takes the "
                "options under it"
            ),
        ),
    ]
    criterion = _criterion(
        "organism",
        "Giardia Assemblage A isolate WB",
        "chosen",
        measured[0],
        4497,
        "Organism",
    ).model_copy(update={"measurements": measured})

    assert counted_clauses(criterion, "organism", noun="gene") == [
        (
            "Organism at the chosen Giardia Assemblage A isolate WB: 4,497 genes; "
            "at all 18 options: 47,060"
        )
    ]
