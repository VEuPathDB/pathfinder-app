from __future__ import annotations

import pytest
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.tools import DeferredToolRequests

from strategist.ai.explore.explore_agent import (
    end_on_questions,
    explore_may_send_back,
)
from strategist.ai.explore.follow_up_questions import suggest_questions
from strategist.domain.follow_ups import ROWS_AT_MOST
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.tests._support.run_context import lead_run_context

_SPEC = OperationalSpec(
    goal="g",
    criteria=[],
    structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="c")),
)


def test_a_reply_with_no_questions_this_turn_is_sent_back() -> None:
    ctx = lead_run_context()

    with pytest.raises(ModelRetry, match="suggest_questions"):
        end_on_questions(ctx, "Signal peptides mark secreted proteins.")
    assert explore_may_send_back(ctx.deps) is True


async def test_a_reply_after_questions_stands() -> None:
    ctx = lead_run_context()
    await suggest_questions(ctx, ["Which of these are exported to the red cell?"])

    assert end_on_questions(ctx, "Here is what I found.") == "Here is what I found."
    assert explore_may_send_back(ctx.deps) is False


def test_an_off_topic_reply_needs_no_questions() -> None:
    ctx = lead_run_context()
    ctx.deps.state.turn_markers.off_topic = True

    assert end_on_questions(ctx, "I help with VEuPathDB.") == "I help with VEuPathDB."


def test_a_parked_card_needs_no_questions() -> None:
    parked = DeferredToolRequests()

    assert end_on_questions(lead_run_context(), parked) is parked


async def test_proposals_and_questions_past_four_rows_are_sent_back() -> None:
    ctx = lead_run_context()
    domain = ctx.deps.state.domain
    labels = [f"Plan {n}" for n in range(3)]
    for label in labels:
        domain.offer_reading(
            OfferedReading(label=label, plan=label, gene_count=1, spec=_SPEC)
        )
    domain.turn_markers.proposed_readings = labels
    await suggest_questions(ctx, ["Why these?", "How do they compare?"])

    with pytest.raises(ModelRetry, match=f"at most {ROWS_AT_MOST} rows"):
        end_on_questions(ctx, "Three plans answer this.")
