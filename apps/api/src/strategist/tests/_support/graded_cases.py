from __future__ import annotations

import datetime

from veupathdb.domain.strategy import CombineOp

from strategist.domain.follow_ups import FINISH_LABEL, FollowUpRow, FollowUpRows
from strategist.domain.modes import BuildAgent
from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
    RecordedCount,
)
from strategist.evals.scoring import ObservedOutcome, score_case

ARMS: tuple[BuildAgent, ...] = ("pipeline", "single")
PROTEIN_CODING = RecordedCount(
    count=5318, build="71", measured_on=datetime.date(2026, 9, 24)
)

FINISH_ROW = FollowUpRow(id="r9", label=FINISH_LABEL, kind="finish")


def an_add_row(row_id: str, label: str) -> FollowUpRow:
    return FollowUpRow(
        id=row_id,
        label=label,
        kind="add_step",
        search_name="GenesByPfamDomain",
        operator=CombineOp.INTERSECT,
    )


def offered(*rows: FollowUpRow) -> FollowUpRows:
    return FollowUpRows(rows=rows, issued=len(rows))


def a_case(expected: ExpectedOutcome, *, turns: int = 1) -> EvalCase:
    return EvalCase(
        name="a-case",
        turns=[f"message {index}" for index in range(turns)],
        site_id="plasmodb",
        assistant_id="strategist",
        rationale="pins an outcome",
        expected=expected,
        gates=GatePlan(policy="leave"),
        provenance=CaseProvenance(
            site="plasmodb",
            assistant="strategist",
            origin="cataloged-failure",
            reference="an-item.md",
            added_at="2026-12-04",
        ),
    )


def fields(case: EvalCase, observed: ObservedOutcome) -> list[str]:
    return [difference.field for difference in score_case(case, observed).differences]


__all__ = [
    "ARMS",
    "FINISH_ROW",
    "PROTEIN_CODING",
    "a_case",
    "an_add_row",
    "fields",
    "offered",
]
