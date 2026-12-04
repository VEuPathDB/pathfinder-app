"""A question about a free-text or range value offers readings the site can
build, each an option that binds its value under its count."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from veupathdb.domain.parameters import StringValue

from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
)
from strategist.domain.strategy.readings import (
    AcceptedReading,
    Reading,
    ReadingChooser,
    ReadValues,
)

EVERY, SHARE = "PLAS=61T AND TOXO=0T", "PLAS>=55T AND TOXO=0T"
_EXPRESSION = "phyletic_expression"
_SHARE_LABEL = "At least 55 of the 61 genomes (90%)"
_SHARE_CAVEAT = "Keeps groups missing from up to 6 genomes"
_PRESENT = "other:present in all Plasmodium species"


def criterion_with(
    criterion_id: str,
    *,
    measurements: list[Measurement],
    bound: str | None = None,
    accepted: AcceptedReading | None = None,
) -> Criterion:
    return Criterion(
        id=criterion_id,
        text="present in all Plasmodium species, absent from Toxoplasma",
        search_name="GroupsByPhyleticPattern",
        resolved_params={}
        if bound is None
        else {_EXPRESSION: BoundValue(value=StringValue(value=bound), source="chosen")},
        param_display_names={_EXPRESSION: "Expression"},
        measurements=measurements,
        result_count=None if bound is None else 395,
        accepted_reading=accepted,
    )


def _counted() -> list[Measurement]:
    return [
        Measurement(kind="reading", param=_EXPRESSION, reading=EVERY, count=395),
        Measurement(kind="reading", param=_EXPRESSION, reading=SHARE, count=1088),
    ]


def _accepted() -> AcceptedReading:
    return AcceptedReading(
        reading=_SHARE_LABEL, caveat=_SHARE_CAVEAT, params={_EXPRESSION: SHARE}
    )


def test_a_picked_reading_carries_the_requirements_it_replaces() -> None:
    read = ReadValues(
        criterion_id="c_plas",
        params={_EXPRESSION: SHARE},
        reading=_SHARE_LABEL,
        caveat=_SHARE_CAVEAT,
        replaces=[_PRESENT],
    )

    assert read.accepted(ReadingChooser.ASSISTANT) == _accepted().model_copy(
        update={"replaces": [_PRESENT]}
    )


def _keyed_readings(*keys: list[str]) -> list[dict[str, str | list[str]]]:
    return [
        {"label": f"At most {n} genomes", "value": f"MICR>=1T AND MICR<={n}T"}
        | ({"requirements": held} if held else {})
        for n, held in zip((3, 5, 10), keys, strict=True)
    ]


@pytest.mark.parametrize(
    "fields", [{"reading": "x" * 121}, {"reading": "r", "caveat": "x" * 301}]
)
def test_an_accepted_reading_is_held_to_the_card_limits(
    fields: dict[str, str],
) -> None:
    with pytest.raises(ValidationError):
        AcceptedReading.model_validate({"params": {_EXPRESSION: SHARE}} | fields)


_ONE = [Reading(label="Every genome", value=EVERY)]


def test_a_reading_label_is_clipped_to_leave_room_for_its_count() -> None:
    assert Reading(label="x" * 91, value=EVERY).label == "x" * 87 + "..."
