from __future__ import annotations

from strategist.evals.case import ExpectedOutcome
from strategist.evals.difference import CaseDifference


def record_differences(
    expected: ExpectedOutcome, turn_record_ids: list[list[str]]
) -> list[CaseDifference]:
    def ids(turn: int) -> list[str]:
        return turn_record_ids[turn] if turn < len(turn_record_ids) else []

    return [
        CaseDifference(
            field=f"sameRecordsAs[{turn}]",
            expected=", ".join(ids(earlier)),
            actual=", ".join(ids(turn)),
        )
        for turn, earlier in sorted(expected.same_records_as.items())
        if not ids(earlier) or set(ids(turn)) != set(ids(earlier))
    ]


__all__ = ["record_differences"]
