"""The conversation keeps every message the researcher wrote for the request it
answers."""

from __future__ import annotations

from assistant_core.conversation.serde import build_checkpoint_serde

from strategist.ai.graph.state import StrategyDomainState
from strategist.assistants.strategist_spec import STRATEGIST_CHECKPOINT_TYPES
from strategist.domain.evidence import NamedControlSet
from strategist.tests._support.separation import recorded_offer

_ASKED = "P. falciparum 3D7 genes with a signal peptide"
_ADDED = "Also require at least 2 transmembrane domains."


def test_each_message_is_kept_once_oldest_first() -> None:
    domain = StrategyDomainState()

    for said in (_ASKED, _ADDED, _ADDED):
        domain.record_request_text(said)

    assert domain.request_messages == [_ASKED, _ADDED]


def test_a_cleared_strategy_takes_its_messages_offers_and_controls_with_it() -> None:
    offer = recorded_offer()
    domain = StrategyDomainState(separation_offers={offer.task_id: offer})
    domain.attach_control_set(NamedControlSet(id="cs-1", name="Kinases"))
    domain.record_request_text(_ASKED)

    domain.set_the_cleared_strategy_aside()

    assert (
        domain.request_messages,
        domain.separation_offers,
        domain.control_sets,
    ) == ([], {}, [])


def test_the_attached_control_sets_survive_the_checkpoint() -> None:
    serde = build_checkpoint_serde(STRATEGIST_CHECKPOINT_TYPES)
    domain = StrategyDomainState()
    domain.attach_control_set(
        NamedControlSet(id="5f1c6a2e-0000-4000-8000-00000000c0de", name="Kinases")
    )

    restored = serde.loads_typed(serde.dumps_typed(domain))

    assert restored == domain
    assert restored.control_sets == domain.control_sets
