"""Unit tests for offline corpus triage auditing."""

from __future__ import annotations

import datetime

from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
    RecordedCount,
)
from strategist.evals.triage import triage_corpus


def _case(
    name: str,
    *,
    turns: list[str],
    expected: ExpectedOutcome,
    site_id: str = "plasmodb",
) -> EvalCase:
    return EvalCase(
        name=name,
        turns=turns,
        site_id=site_id,
        assistant_id="strategist",
        rationale="triage fixture",
        expected=expected,
        gates=GatePlan(policy="leave"),
        provenance=CaseProvenance(
            site=site_id,
            assistant="strategist",
            origin="uat-flow",
            reference="uat/x",
            added_at="2026-12-09",
        ),
    )


def test_triage_flags_do_nothing_passes_duplicates_quotes_and_tool_prompts() -> None:
    cases = [
        _case(
            "loose-case",
            turns=["Same prompt"],
            expected=ExpectedOutcome(builds_strategy=None),
        ),
        _case(
            "dup-case",
            turns=["Same prompt"],
            expected=ExpectedOutcome(builds_strategy=False),
        ),
        _case(
            "quoted-case",
            turns=["Find genes", "549 feels like a lot, filter tighter"],
            expected=ExpectedOutcome(
                builds_strategy=True,
                root_count=RecordedCount(
                    count=549,
                    build="71",
                    measured_on=datetime.date(2026, 9, 24),
                ),
            ),
        ),
        _case(
            "tool-case",
            turns=["Call get_live_strategy_state on the strategy"],
            expected=ExpectedOutcome(builds_strategy=True),
        ),
    ]
    report = triage_corpus(cases)
    assert report.total_cases == 4
    assert report.passes_do_nothing == ["dup-case", "loose-case"]
    assert report.duplicate_turn_groups == [["dup-case", "loose-case"]]
    assert report.scripted_count_quotes == ["quoted-case"]
    assert report.product_tool_prompts == ["tool-case"]
    assert report.missing_gold_readings == ["loose-case", "quoted-case", "tool-case"]
