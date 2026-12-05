from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from assistant_core.persistence.models import Conversation

from strategist.ai.lead.turn_facts import turn_facts
from strategist.persistence.models import ConversationStrategyView
from strategist.services.strategies.session_factory import thread_strategy_session
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.record_classes import serve_record_classes
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_STORED = {
    "recordType": "transcript",
    "root": {
        "id": "step_both",
        "searchName": "__combine__",
        "operator": "INTERSECT",
        "primaryInput": {"id": "step_taxon", "searchName": "GenesByTaxon"},
        "secondaryInput": {"id": "step_other", "searchName": "GenesByTaxon"},
    },
}


def _thread() -> tuple[Conversation, ConversationStrategyView]:
    conversation = Conversation(
        id=UUID("6f1c2e0a-0000-4000-8000-000000000013"),
        user_id=UUID("6f1c2e0a-0000-4000-8000-000000000014"),
        site_id="plasmodb",
        name="taxon genes",
        assistant_id="strategist",
        created_at=datetime(2026, 12, 5, tzinfo=UTC),
        updated_at=datetime(2026, 12, 5, tzinfo=UTC),
    )
    return conversation, ConversationStrategyView(strategy_ast=_STORED)


async def test_a_later_turn_counts_the_stored_steps_in_their_own_noun(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    serve_record_classes(monkeypatch)
    session = await thread_strategy_session("plasmodb", *_thread())
    session.sync_state = WDKSyncState(
        step_counts={"step_taxon": 5720, "step_other": 649, "step_both": 498}
    )

    facts = turn_facts(lead_deps(pipeline_state("plasmodb"), strategy_session=session))

    assert {step.step_id: step.record_noun for step in facts.steps} == {
        "step_taxon": "gene",
        "step_other": "gene",
        "step_both": "gene",
    }
