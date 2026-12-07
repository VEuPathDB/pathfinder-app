from __future__ import annotations

from dataclasses import replace

from pydantic_ai import RunContext
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import pinned_open_rows, pinned_row_outcome
from strategist.domain.follow_ups import (
    FINISH_LABEL,
    SITE_NOT_READ,
    STALE,
    FollowUpRow,
    FollowUpRows,
    RowOutcome,
)
from strategist.tests._support.run_context import lead_run_context, run_context_for

_ROW = FollowUpRow(
    id="r2",
    label="Keep those expressed in blood stages",
    kind="add_step",
    search_name="GenesByRNASeqEvidence",
    parameters={"stage": ["blood"]},
    operator=CombineOp.INTERSECT,
)


def _with_rows(*rows: FollowUpRow) -> RunContext[LeadDeps]:
    ctx = lead_run_context()
    ctx.deps.state.domain.follow_ups = FollowUpRows().replaced_by(rows)
    return run_context_for(replace(ctx.deps), None)


def _clicked(outcome: RowOutcome) -> RunContext[LeadDeps]:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.row_outcome = outcome
    return ctx


def test_the_open_rows_are_named_with_their_measured_counts() -> None:
    finish = FollowUpRow(id="r3", label=FINISH_LABEL, kind="finish")
    ctx = _with_rows(_ROW.model_copy(update={"count": 410}), finish)

    assert (pinned_open_rows(ctx), pinned_open_rows(lead_run_context())) == (
        (
            "The rows offered before this turn, which the researcher may click:\n"
            "- Keep those expressed in blood stages (410 genes)\n"
            f"- {FINISH_LABEL}"
        ),
        None,
    )


def test_rows_offered_during_the_turn_leave_the_pin_as_the_turn_began() -> None:
    ctx = _with_rows(_ROW)
    before = pinned_open_rows(ctx)
    finish = FollowUpRow(id="r3", label=FINISH_LABEL, kind="finish")

    ctx.deps.state.domain.follow_ups = FollowUpRows().replaced_by([finish])

    assert (before, pinned_open_rows(ctx)) == (
        (
            "The rows offered before this turn, which the researcher may click:\n"
            "- Keep those expressed in blood stages"
        ),
        before,
    )


def test_an_applied_row_is_named_with_the_count_it_reached() -> None:
    ctx = _clicked(RowOutcome(applied=True, row=_ROW, count=410))

    assert (pinned_row_outcome(ctx), pinned_row_outcome(lead_run_context())) == (
        (
            'The researcher clicked the row "Keep those expressed in blood stages". '
            "It was applied before this turn, and the strategy now counts 410 "
            "genes. Say what changed and offer fresh rows."
        ),
        None,
    )


def test_a_stale_row_is_named_as_not_applied() -> None:
    ctx = _clicked(RowOutcome.refused(_ROW, STALE))

    assert pinned_row_outcome(ctx) == (
        'The researcher clicked the row "Keep those expressed in blood stages", '
        "but its step changed on the site after the row was offered, so nothing "
        "was applied. Say so, read the strategy and offer fresh rows."
    )


def test_a_row_the_site_could_not_be_read_for_is_named_in_words() -> None:
    ctx = _clicked(RowOutcome.refused(_ROW, SITE_NOT_READ))

    assert pinned_row_outcome(ctx) == (
        'The researcher clicked the row "Keep those expressed in blood stages". '
        "Nothing was applied: the site did not answer the read the row needs. "
        "Say so and offer what can be done."
    )


def test_a_refused_row_is_named_with_its_reason() -> None:
    ctx = _clicked(RowOutcome.refused(_ROW, "stage: the site holds no such value"))

    assert pinned_row_outcome(ctx) == (
        'The researcher clicked the row "Keep those expressed in blood stages". '
        "Nothing was applied: stage: the site holds no such value. "
        "Say so and offer what can be done."
    )
