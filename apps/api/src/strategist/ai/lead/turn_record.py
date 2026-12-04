"""What the turn did, as the Lead's reply must account for it."""

from __future__ import annotations

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict

from strategist.ai.graph.turn_records import CreatedControlSet
from strategist.ai.lead.intent import (
    NamedControls,
)
from strategist.ai.lead.ledger_sections import (
    BuildSection,
    VerificationSection,
)
from strategist.domain.column_reach import StepReach
from strategist.domain.strategy.operational_spec import (
    Criterion,
)
from strategist.domain.turn_facts import TurnFacts


class TurnRecord(CamelModel):
    """What this turn did, as the reply must account for it."""

    model_config = ConfigDict(frozen=True)

    changed_strategy: bool
    eda_criterion_pending: Criterion | None
    eda_workflow_started: bool
    turn_builds: bool
    framed: bool
    off_topic: bool
    build_section: BuildSection
    verification_section: VerificationSection
    created_control_sets: tuple[CreatedControlSet, ...]
    # What the turn shows beside its reply.
    facts: TurnFacts = TurnFacts()
    # The values a frame pass of this turn left for the user to choose.
    frame_open_questions: tuple[str, ...] = ()
    answered_a_card: bool = False
    # The reply is the one a card call carries, and the card asks its question.
    ends_on_a_card: bool = False
    # The refusal that stands while the message holds no accepted classification.
    # The turn re-enters a call the thread parked, and answers no new message.
    resumes_parked_call: bool = False
    # The controls the accepted classification says the message names.
    named_controls: NamedControls | None = None
    unfollowed_reach: StepReach | None = None
    unmet_requirements: tuple[str, ...] = ()
