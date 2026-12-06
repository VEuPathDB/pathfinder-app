from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from veupathdb.domain.strategy import CombineOp, StepKind, StrategyStep

from strategist.domain.follow_ups import (
    BUILD_ONTO_OPENING,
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
from strategist.domain.strategy.reading_plan import OfferedReading, OntoStrategy
from strategist.domain.strategy.revision import step_revision

_SPEC = OperationalSpec(
    goal="g",
    criteria=[],
    structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="c")),
)


def _reading(
    label: str, gene_count: int | None, onto: OntoStrategy | None = None
) -> OfferedReading:
    return OfferedReading(
        label=label, plan=label, gene_count=gene_count, spec=_SPEC, onto=onto
    )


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


def _onto_row(**fields: Any) -> FollowUpRow:
    return FollowUpRow.model_validate(
        {
            "id": "r1",
            "label": f"{BUILD_ONTO_OPENING}Essential",
            "kind": "build",
            "reading": "Essential",
            "operator": CombineOp.INTERSECT,
            "target_step_id": "a",
            "target_revision": "rev-a",
            **fields,
        }
    )


def test_a_reading_onto_the_strategy_offers_a_row_that_builds_onto_its_root() -> None:
    onto = OntoStrategy(
        operator=CombineOp.INTERSECT, root_step_id="a", root_revision="rev-a"
    )
    store = FollowUpRows()
    rows = store.offered(store.explore_offer([_reading("Essential", 41, onto)], []))

    assert [
        (r.kind, r.label, r.operator, r.count, r.target_step_id, r.target_revision)
        for r in rows.rows
    ] == [
        (
            "build",
            f"{BUILD_ONTO_OPENING}Essential",
            CombineOp.INTERSECT,
            41,
            "a",
            "rev-a",
        )
    ]


def test_a_build_row_onto_the_strategy_joins_its_root_by_a_counted_operator() -> None:
    with pytest.raises(ValidationError, match="starts with"):
        _onto_row(label=f"{BUILD_OPENING}Essential")
    with pytest.raises(ValidationError, match="INTERSECT, UNION or MINUS"):
        _onto_row(operator=CombineOp.RMINUS)
    with pytest.raises(ValidationError, match="names the root step"):
        _onto_row(target_revision=None)


def test_an_onto_row_is_stale_once_the_root_or_its_tree_moves() -> None:
    a = StrategyStep(id="a", search_name="GenesByTaxon", kind=StepKind.SEARCH)
    b = StrategyStep(id="b", search_name="GenesByText", kind=StepKind.SEARCH)
    held = {"a": a}
    current = _onto_row(target_revision=step_revision(held, "a"))

    assert [
        current.stale_onto(held, "a"),
        current.stale_onto({"a": a, "b": b}, "b"),
        _onto_row().stale_onto(held, "a"),
    ] == [False, True, True]
