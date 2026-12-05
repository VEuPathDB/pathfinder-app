from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.follow_ups import (
    BUILD_OPENING,
    FINISH_LABEL,
    ROWS_AT_MOST,
    FollowUpRow,
    FollowUpRows,
    RowOffer,
)
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.reading_plan import OfferedReading

_SPEC = OperationalSpec(
    goal="g",
    criteria=[],
    structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="c")),
)


def _reading(label: str, gene_count: int | None) -> OfferedReading:
    return OfferedReading(label=label, plan=label, gene_count=gene_count, spec=_SPEC)


def test_a_build_row_names_the_reading_it_builds() -> None:
    with pytest.raises(ValidationError, match="names the reading"):
        FollowUpRow(id="r1", label=f"{BUILD_OPENING}Kinases", kind="build")
    with pytest.raises(ValidationError, match="starts with"):
        FollowUpRow(id="r1", label="Kinases", kind="build", reading="Kinases")


def test_a_question_row_carries_no_count() -> None:
    with pytest.raises(ValidationError, match="no count"):
        FollowUpRow(id="r1", label="Which stage?", kind="ask", count=3)


def test_a_question_row_goes_to_explore_and_a_build_row_to_build() -> None:
    asked = FollowUpRow(id="r1", label="Which stage?", kind="ask")
    built = FollowUpRow(
        id="r2", label=f"{BUILD_OPENING}Kinases", kind="build", reading="Kinases"
    )
    assert (asked.route, built.route) == ("explore", "build")


def test_explore_offers_a_build_row_per_reading_then_its_questions() -> None:
    store = FollowUpRows(issued=2)
    rows = store.offered(
        store.explore_offer(
            [_reading("Kinases", 412), _reading("Secreted kinases", None)],
            ["Which of these are essential in blood stages?"],
        )
    )

    assert [(r.id, r.kind, r.label, r.reading, r.count) for r in rows.rows] == [
        ("r3", "build", f"{BUILD_OPENING}Kinases", "Kinases", 412),
        ("r4", "build", f"{BUILD_OPENING}Secreted kinases", "Secreted kinases", None),
        ("r5", "ask", "Which of these are essential in blood stages?", None, None),
    ]
    assert rows.issued == 5


def test_an_offer_of_more_than_four_rows_is_refused() -> None:
    store = FollowUpRows()
    readings = [_reading(f"Plan {n}", n) for n in range(3)]

    with pytest.raises(ValidationError, match=f"at most {ROWS_AT_MOST} rows"):
        store.explore_offer(readings, ["Why these?", "How do they compare?"])


def test_four_rows_are_taken() -> None:
    store = FollowUpRows()
    offer = store.explore_offer([_reading("Plan", 3)], ["Why?", "How?", "What next?"])

    assert len(store.offered(offer).rows) == ROWS_AT_MOST


def test_built_rows_come_before_the_questions_they_are_offered_with() -> None:
    store = FollowUpRows(issued=1)
    [first, second] = store.ids_for(2)
    built = (FollowUpRow(id=first, label=FINISH_LABEL, kind="finish"),)
    rows = store.offered(RowOffer(built=built, questions=("Why these genes?",)))

    assert [(r.id, r.kind) for r in rows.rows] == [(first, "finish"), (second, "ask")]
