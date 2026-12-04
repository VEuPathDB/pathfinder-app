from __future__ import annotations

import json
from pathlib import Path

from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.ai.lead.message_intent import intent_of
from strategist.domain.message_reading import MessageReading, StatedRequest
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    UntypedValue,
)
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

    handed = agent_deps_for(lead_deps(state)).agent_state
    state.domain.set_the_request_aside()

    assert (handed.offered_alternatives, state.domain.offered_alternatives) == (
        [_OFFERED],
        [],
    )


def _named(name: str) -> Constraint:
    return Constraint(
        id=f"r_{name}",
        kind=ConstraintKind.UNTYPED,
        requested_value=name,
        label=name,
        quote=name,
        source=ConstraintSource.USER_EXPLICIT,
        value=UntypedValue(text=name),
    )


_INTERPRO, _PFAM = _named("InterPro"), _named("Pfam")


def test_the_frame_holds_the_gene_ids_the_reader_named() -> None:
    state = pipeline_state("microsporidiadb", user_prompt=_MESSAGE)
    read = StatedRequest(named_gene_ids=["ECU01_0010"])

    handed = agent_deps_for(
        lead_deps(state, intent=intent_of(_reading(), read))
    ).agent_state

    assert handed.named_gene_ids == ["ECU01_0010"]
