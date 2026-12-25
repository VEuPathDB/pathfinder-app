from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.follow_ups import (
    FINISH_LABEL,
    FollowUpRow,
    FollowUpRows,
    RowOffer,
)


def test_a_question_row_carries_no_count() -> None:
    with pytest.raises(ValidationError, match="no count"):
        FollowUpRow(id="r1", label="Which stage?", kind="ask", count=3)


def test_a_question_row_routes_to_build() -> None:
    asked = FollowUpRow(id="r1", label="Which stage?", kind="ask")
    assert asked.route == "build"


def test_built_rows_come_before_the_questions_they_are_offered_with() -> None:
    store = FollowUpRows(issued=1)
    [first, second] = store.ids_for(2)
    built = (FollowUpRow(id=first, label=FINISH_LABEL, kind="finish"),)
    rows = store.offered(RowOffer(built=built, questions=("Why these genes?",)))

    assert [(r.id, r.kind) for r in rows.rows] == [(first, "finish"), (second, "ask")]
