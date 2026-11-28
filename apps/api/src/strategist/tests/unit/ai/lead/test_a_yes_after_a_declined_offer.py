"""A bare yes after a declined offer is refused, and never read as a build."""

from __future__ import annotations

import pytest
from assistant_core.graph.turn_state import PendingApproval

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import approval_reader
from strategist.ai.lead.intent_gate import (
    DECLINED_OFFER_REFUSAL,
    bare_assent_refusal,
)
from strategist.ai.lead.proposal import AddCriterionChange, DeclinedProposal
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.strategy.questions import OpenQuestion
from strategist.tests._support.scripted import approving
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_DECLINED = DeclinedProposal(
    question="Refine the strategy to require 1:1:1 syntenic orthologs?",
    proposed_changes=[
        AddCriterionChange(
            sentence="Require 1:1:1 syntenic orthologs in Aedes aegypti",
            search_name="GenesOrthologousToAGivenGene",
        )
    ],
)


def _deps(prompt: str, *, declined: DeclinedProposal | None = _DECLINED) -> LeadDeps:
    domain = StrategyDomainState(declined_proposal=declined)
    return lead_deps(pipeline_state(user_prompt=prompt, domain=domain))


def test_the_refusal_is_the_fixed_sentence() -> None:
    assert DECLINED_OFFER_REFUSAL == (
        "You declined the last offer. Say what to change, or ask me to offer it again."
    )


_ASSENT = "Yes, do it."


@pytest.fixture(autouse=True)
def _read_as_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(approval_reader, "scripted", approving(_ASSENT))


async def test_a_reply_read_as_approval_after_a_declined_offer_is_refused() -> None:
    assert await bare_assent_refusal(_deps(_ASSENT)) == DECLINED_OFFER_REFUSAL


def _with_open_card(deps: LeadDeps) -> LeadDeps:
    deps.state.pending_approval = PendingApproval(
        phase="lead", tool_call_id="call_propose", tool_name="propose_changes"
    )
    return deps


def _with_open_question(deps: LeadDeps) -> LeadDeps:
    deps.state.domain.open_questions = [
        OpenQuestion(question="Use the 3D7 strain?", recommended_value="3D7")
    ]
    return deps


async def test_every_other_turn_takes_the_existing_classification() -> None:
    turns = {
        "no declined offer": _deps(_ASSENT, declined=None),
        "a card open to answer": _with_open_card(_deps(_ASSENT)),
        "a question open to answer": _with_open_question(_deps(_ASSENT)),
        "not read as approval": _deps("Yes, but only the Aedes orthologs."),
    }

    refusals = {name: await bare_assent_refusal(deps) for name, deps in turns.items()}

    assert refusals == dict.fromkeys(turns)
