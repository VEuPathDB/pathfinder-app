"""A case states the phrases a reply of an earlier turn must carry."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.evals.case import CaseProvenance, EvalCase, ExpectedOutcome, GatePlan
from strategist.evals.difference import CaseDifference
from strategist.evals.scoring import ObservedOutcome, score_case


def _case(expected: ExpectedOutcome, *turns: str) -> EvalCase:
    return EvalCase(
        name="a-case",
        turns=list(turns) or ["P. falciparum 3D7 genes with a signal peptide"],
        site_id="plasmodb",
        assistant_id="strategist",
        rationale="pins the turn phrases",
        expected=expected,
        gates=GatePlan(policy="leave"),
        provenance=CaseProvenance(
            site="plasmodb",
            assistant="strategist",
            origin="cataloged-failure",
            reference="an-item.md",
            added_at="2026-09-28",
        ),
    )


def test_an_earlier_turn_reply_is_held_to_its_own_phrases() -> None:
    case = _case(
        ExpectedOutcome(
            builds_strategy=True,
            turn_reply_mentions={0: ["10 reads"]},
            turn_reply_omits={0: ["734.0197714535435"]},
        ),
        "Raise the fold change to 4-fold.",
        "Which kinases remain?",
    )
    observed = ObservedOutcome(
        built_strategy=True,
        turn_replies=["The floor is 734.0197714535435.", "Three kinases remain."],
        reply_text="Three kinases remain.",
    )

    score = score_case(case, observed)

    assert score.differences == [
        CaseDifference(
            field="turnReplyMentions.0",
            expected="10 reads",
            actual="The floor is 734.0197714535435.",
            read="the facts part and the reply",
        ),
        CaseDifference(
            field="turnReplyOmits.0",
            expected="734.0197714535435",
            actual="The floor is 734.0197714535435.",
            read="the reply",
        ),
    ]


def test_an_earlier_turn_reply_that_carries_its_phrases_passes() -> None:
    case = _case(
        ExpectedOutcome(builds_strategy=True, turn_reply_mentions={0: ["10 reads"]}),
        "Raise the fold change to 4-fold.",
        "Which kinases remain?",
    )
    observed = ObservedOutcome(
        built_strategy=True,
        turn_replies=["The floor is the site's 10 reads.", "Three remain."],
    )

    assert score_case(case, observed).passed is True


def test_a_turn_the_run_never_reached_reads_as_an_empty_reply() -> None:
    case = _case(
        ExpectedOutcome(builds_strategy=True, turn_reply_mentions={1: ["216"]}),
        "Find the VSP genes.",
        "How many have a signal peptide?",
    )

    score = score_case(case, ObservedOutcome(built_strategy=True, turn_replies=["x"]))

    assert score.differences == [
        CaseDifference(
            field="turnReplyMentions.1",
            expected="216",
            actual="",
            read="the facts part and the reply",
        )
    ]


def test_a_turn_phrase_names_a_turn_the_case_has() -> None:
    with pytest.raises(ValidationError, match="turn 2"):
        _case(
            ExpectedOutcome(builds_strategy=True, turn_reply_omits={2: ["uuid"]}),
            "first",
            "second",
        )


def test_the_turn_phrases_are_de_identified_text() -> None:
    case = _case(
        ExpectedOutcome(
            builds_strategy=True, turn_reply_mentions={0: ["ada@example.org"]}
        ),
    )

    with pytest.raises(ValueError, match="email"):
        case.assert_de_identified()
