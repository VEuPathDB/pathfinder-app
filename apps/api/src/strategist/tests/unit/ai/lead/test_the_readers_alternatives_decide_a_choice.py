from __future__ import annotations

import json
from pathlib import Path

from veupathdb.domain.parameters import SinglePickValue, VocabOption

from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.ai.lead.message_intent import intent_of
from strategist.domain.message_reading import MessageReading, StatedRequest
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
)
from strategist.domain.strategy.value_choice import choices_judged, with_choice
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_E10 = json.loads(
    (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "turns"
        / "e10_domain_database.json"
    ).read_text()
)
_MESSAGE: str = _E10["message"]
_OFFERED = "an InterPro or Pfam search"
_DATABASES = [
    VocabOption.model_validate(v) for v in _E10["domainDatabase"]["vocabulary"]
]
_READ = {
    "goal": "Compare a domain search with a gene name search for polar tube proteins",
    "alternatives": [_OFFERED, "an InterPro search alone"],
}


def _reading() -> MessageReading:
    return MessageReading(effect="new", wants="compare", read_by="model")


def _read() -> StatedRequest:
    return StatedRequest.model_validate(_READ).within(_MESSAGE, {}, {})


def test_the_reader_keeps_only_alternatives_the_message_holds() -> None:
    stated = StatedRequest.model_validate(_READ)

    assert (stated.quotes_outside(_MESSAGE), _read().alternatives) == (
        ["an InterPro search alone"],
        [_OFFERED],
    )


def test_the_thread_hands_the_frame_each_alternative_once_until_set_aside() -> None:
    state = pipeline_state("microsporidiadb", user_prompt=_MESSAGE)
    intent = intent_of(_reading(), _read())
    state.domain.record_intent(intent, request_text=_MESSAGE)
    state.domain.record_intent(intent, request_text=_MESSAGE)

    handed = agent_deps_for(lead_deps(state), call_id="t1").agent_state
    state.domain.set_the_request_aside()

    assert (handed.offered_alternatives, state.domain.offered_alternatives) == (
        [_OFFERED],
        [],
    )


def test_the_database_bound_among_the_offered_ones_is_chosen() -> None:
    held = BoundValue(value=SinglePickValue(value="Pfam"), source="default")
    chosen = with_choice(held, _DATABASES, [_MESSAGE], _read().alternatives, "picked")
    spec = OperationalSpec(
        criteria=[Criterion(id="c_domain", text="t", resolved_params={"db": chosen})]
    )

    [judged] = choices_judged(spec, "c_domain", {"db": chosen}).values()

    assert (judged.source, judged.basis) == ("chosen", "picked")
