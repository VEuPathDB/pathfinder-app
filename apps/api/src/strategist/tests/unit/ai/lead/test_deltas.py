"""The typed results a sub-agent dispatch hands back to the Lead."""

from __future__ import annotations

from strategist.ai.lead.deltas import (
    FrameResult,
)
from strategist.domain.strategy.constraints import ConstraintKind
from strategist.domain.strategy.questions import SlotQuestion


def test_frame_result_disposition_default_spec_ready() -> None:
    result = FrameResult()
    assert result.disposition == "spec_ready"
    assert result.open_questions == []


def test_frame_result_needs_user_carries_questions() -> None:
    """An open slot names the dimension its answer states."""
    result = FrameResult(
        disposition="needs_user",
        open_questions=[
            SlotQuestion(
                question="Which RNA-seq dataset?",
                dimension=ConstraintKind.DATA_TYPE,
            )
        ],
    )
    assert result.disposition == "needs_user"
    assert [(q.question, q.dimension) for q in result.open_questions] == [
        ("Which RNA-seq dataset?", ConstraintKind.DATA_TYPE)
    ]


def test_a_pass_that_stops_on_the_user_names_its_dimensionless_questions() -> None:
    """A question that decides nothing leaves the next turn nothing to bind."""
    result = FrameResult(
        disposition="needs_user",
        open_questions=[SlotQuestion(question="Which RNA-seq dataset?")],
    )

    assert result.undecided_questions == ["Which RNA-seq dataset?"]


def test_a_pass_that_asks_nothing_takes_any_question_list() -> None:
    """The refusal is about a pass that stops on the user, and only that."""
    result = FrameResult(
        open_questions=[SlotQuestion(question="Which RNA-seq dataset?")],
    )

    assert result.disposition == "spec_ready"
