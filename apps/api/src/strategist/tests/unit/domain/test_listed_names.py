from __future__ import annotations

from strategist.domain.listed_names import joined


def test_names_join_with_and() -> None:
    assert [joined([]), joined(["A"]), joined(["A", "B"]), joined(["A", "B", "C"])] == [
        "",
        "A",
        "A and B",
        "A, B and C",
    ]


def test_names_join_with_or() -> None:
    assert [joined(["A", "B"], "or"), joined(["A", "B", "C"], "or")] == [
        "A or B",
        "A, B or C",
    ]
