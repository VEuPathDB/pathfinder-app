"""The organism a request runs in is never offered for withdrawal when a pass
reports the site lacks a search for it. A question about a criterion no binding
recorded links nothing, so it keeps its prompt and takes an answer in the
researcher's words, and the drop and keep options ask a question of their own."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import PendingApproval, UserQuestionAnswer

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import frame_dispatch
from strategist.ai.lead.deltas import FrameResult
from strategist.ai.lead.frame_dispatch import frame_work_order, run_frame
from strategist.ai.lead.lead_consult import consult_user
from strategist.ai.lead.recorded_cards import the_card_asked
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.constraints import ConstraintKind
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.question_options import Keep, Withdraw
from strategist.domain.strategy.questions import SlotQuestion
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    read_by_the_reader,
    requirement,
    site_lacks,
)

_REQUEST = "Find P. falciparum 3D7 genes with a predicted GPI anchor"
_ORGANISM = requirement(ConstraintKind.ORGANISM, "organism", "P. falciparum 3D7")
_GPI = requirement(
    ConstraintKind.UNTYPED, "predicted GPI anchor", "predicted GPI anchor"
)
_SUBSTITUTE = SlotQuestion(
    question=(
        "VEuPathDB does not provide a predicted GPI-anchor search. Should I "
        "substitute the nearest available predicted signal-peptide search, or "
        "the predicted exported-protein search?"
    ),
    dimension=ConstraintKind.PROPERTY,
    recommended_value="Predicted Signal Peptide",
    options=["Predicted Signal Peptide", "Exported Protein"],
    criterion_id="c_predicted_gpi_anchor",
)


def _deps(monkeypatch: pytest.MonkeyPatch) -> LeadDeps:
    """A pass that binds nothing and reports every requirement as lacking a search."""

    async def _fake(**kwargs: Any) -> FrameResult:
        kwargs["agent_deps"].agent_state.operational_spec_draft.goal = _REQUEST
        return FrameResult(
            disposition="needs_user",
            open_questions=[_SUBSTITUTE],
            requirement_problems=site_lacks("R1", "R2"),
        )

    monkeypatch.setattr(frame_dispatch, "stream_sub_agent", _fake)
    return lead_deps(
        pipeline_state(
            "plasmodb",
            user_prompt=_REQUEST,
            user_message_id=uuid4(),
            domain=StrategyDomainState(
                requirements=[_ORGANISM, _GPI],
                operational_spec=OperationalSpec(goal=_REQUEST),
            ),
        )
    )


async def _framed(deps: LeadDeps) -> FrameResult:
    result = await run_frame(
        deps=deps, parent_tool_call_id="t1", work_order=frame_work_order("go", deps)
    )
    assert isinstance(result, FrameResult)
    return result


_DROP = (
    "No search on this site states 'predicted GPI anchor'. Drop it from the request?"
)


@pytest.mark.asyncio
async def test_the_card_asks_about_the_gpi_anchor_and_not_the_organism(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deps = _deps(monkeypatch)

    result = await _framed(deps)

    assert [
        (q.question, [(o.label, o.binding) for o in q.options])
        for q in deps.state.domain.open_questions
    ] == [
        (_SUBSTITUTE.question, []),
        (
            _DROP,
            [
                ("Drop predicted GPI anchor", Withdraw(constraint_id=_GPI.id)),
                ("Keep predicted GPI anchor", Keep(constraint_id=_GPI.id)),
            ],
        ),
    ]
    assert [q.prompt for q in result.card_questions] == [_SUBSTITUTE.question, _DROP]


@pytest.mark.asyncio
async def test_a_substitute_named_in_words_is_recorded_and_the_organism_stays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deps = _deps(monkeypatch)
    written = (await _framed(deps)).card_questions
    shown = {
        q.prompt: q.id
        for q in the_card_asked(written, deps.state.domain.open_questions)
    }
    deps.state.pending_approval = PendingApproval(
        phase="lead", tool_call_id="call_card", tool_name="consult_user"
    )
    deps.state.user_question_answers = {
        "call_card": [
            UserQuestionAnswer(
                question_id=shown[_SUBSTITUTE.question],
                prompt=_SUBSTITUTE.question,
                note="Predicted Signal Peptide",
            ),
            UserQuestionAnswer(
                question_id=shown[_DROP],
                prompt=_DROP,
                chosen_labels=["Drop predicted GPI anchor"],
            ),
        ]
    }
    signal = "Predicted Signal Peptide"
    read_by_the_reader(
        deps.state, signal, requirement(ConstraintKind.PROPERTY, signal, signal)
    )

    await consult_user(
        run_context_for(deps, "call_card"),
        questions=written,
        reply="Two questions.",
    )

    assert [(c.kind, c.requested_value) for c in deps.state.domain.requirements] == [
        (ConstraintKind.ORGANISM, "P. falciparum 3D7"),
        (ConstraintKind.PROPERTY, "Predicted Signal Peptide"),
    ]
