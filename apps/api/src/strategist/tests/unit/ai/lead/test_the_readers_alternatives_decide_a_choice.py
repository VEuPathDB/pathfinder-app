from __future__ import annotations

import json
from pathlib import Path

from veupathdb.domain.parameters import SinglePickValue

from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.ai.lead.message_intent import intent_of
from strategist.domain.message_reading import MessageReading, StatedRequest
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    UntypedValue,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.value_choice import (
    choices_judged,
    spec_judged,
    with_choice,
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

    handed = agent_deps_for(lead_deps(state), call_id="t1").agent_state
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


def _stated(criterion_id: str, asked: Constraint) -> Criterion:
    held = BoundValue(
        value=SinglePickValue(value=asked.quote),
        source="stated",
        basis=asked.quote,
    )
    return Criterion(
        id=criterion_id,
        text="t",
        resolved_params={"db": held},
        answers=[RequirementLink(requirement=asked.id, param="db")],
    )


def _offered(criterion: Criterion, asked: Constraint) -> Criterion:
    chosen = with_choice(
        criterion.resolved_params["db"],
        asked,
        [_INTERPRO, _PFAM],
        _read().alternatives,
        "picked",
    )
    return criterion.model_copy(update={"resolved_params": {"db": chosen}})


def test_the_database_bound_among_the_offered_ones_is_chosen() -> None:
    pfam = _offered(_stated("c_domain", _PFAM), _PFAM)

    [judged] = choices_judged(
        OperationalSpec(criteria=[pfam]), pfam, [_INTERPRO, _PFAM]
    ).values()

    assert (judged.source, judged.basis) == ("chosen", "picked")


def test_both_offered_databases_bound_stay_stated() -> None:
    pfam = _offered(_stated("c_pfam", _PFAM), _PFAM)
    interpro = _offered(_stated("c_interpro", _INTERPRO), _INTERPRO)
    spec = OperationalSpec(criteria=[pfam, interpro])

    judged = spec_judged(spec, [_INTERPRO, _PFAM])

    assert [c.resolved_params["db"].source for c in judged.criteria] == [
        "stated",
        "stated",
    ]


def test_a_database_offered_with_none_beside_it_takes_no_choice() -> None:
    held = _stated("c_pfam", _PFAM).resolved_params["db"]

    assert with_choice(held, _PFAM, [_PFAM], _read().alternatives, "x") == held


def test_the_frame_holds_the_gene_ids_the_reader_named() -> None:
    state = pipeline_state("microsporidiadb", user_prompt=_MESSAGE)
    read = StatedRequest(named_gene_ids=["ECU01_0010"])

    handed = agent_deps_for(
        lead_deps(state, intent=intent_of(_reading(), read)), call_id="t1"
    ).agent_state

    assert handed.named_gene_ids == ["ECU01_0010"]
