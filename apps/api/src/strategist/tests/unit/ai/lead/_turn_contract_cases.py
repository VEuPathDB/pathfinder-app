"""Replies and turn records the turn-contract tests share."""

from __future__ import annotations

from uuid import uuid4

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.intent import IntentClassification
from strategist.ai.lead.turn_contract import LeadResponse, LeadTurnState
from strategist.domain.strategy.build_outcome import BuildOutcome
from strategist.domain.strategy.questions import (
    AskedQuestion,
)
from strategist.tests._support.held_counts import session_holding
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    user_intent,
)

REPORTS_THE_STRATEGY = "The essentiality step filters nothing, so I left it."
BLAMING_REPLY = (
    "I kept every requirement you stated. Please try the build again once the "
    "site finishes refreshing the plan's search bindings; I will then "
    "materialize and verify it without changing these requirements."
)
REAL_FAILURE_REPLY = (
    "VEuPathDB refused the organism value on one step, so the build pushed the "
    "other steps only. Try again later once I re-bind that criterion."
)
REDIRECT = (
    "I build and check search strategies on the VEuPathDB sites, and run "
    "enrichment, EDA and exports on what they return. Ask me one of those and "
    "I will take it from there."
)
AN_ESSAY = "A linked list is a chain of nodes. " * 20

DATASET = "DS_70dd50fed7"


def reply(
    prose: str,
    *,
    next_state: LeadTurnState = "await_user",
    questions: list[AskedQuestion] | None = None,
) -> LeadResponse:
    return LeadResponse(
        prose=prose,
        next_state=next_state,
        asked_questions=list(questions or []),
    )


def reading_deps() -> LeadDeps:
    """A turn that read the strategy and wrote nothing."""
    state = pipeline_state(user_prompt="How does that step define essential?")
    state.user_message_id = uuid4()
    state.turn_markers.intent_classified = True
    state.domain.last_build_outcome = BuildOutcome(
        pushed_step_ids=["s1", "s2", "s3"],
    )
    return lead_deps(
        state, strategy_session=session_holding("plasmodb", "s3", "GenesByText", 1)
    )


def building_deps(*, verified: bool = True) -> LeadDeps:
    """A turn that pushed a build, checked unless the caller says otherwise."""
    state = pipeline_state(user_prompt="Add an essentiality filter.")
    state.user_message_id = uuid4()
    state.record_build(BuildOutcome(pushed_step_ids=["s1"]))
    state.turn_markers.verified = verified
    return lead_deps(
        state, strategy_session=session_holding("plasmodb", "s1", "GenesByText", 132)
    )


def off_topic_deps(
    classification: IntentClassification = IntentClassification.OFF_TOPIC,
) -> LeadDeps:
    deps = lead_deps(
        pipeline_state(
            user_prompt="Write me a Python script that reverses a linked list.",
            user_message_id=uuid4(),
        ),
        intent=user_intent(classification),
    )
    deps.state.turn_markers.intent_classified = True
    return deps
