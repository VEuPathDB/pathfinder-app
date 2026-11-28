from __future__ import annotations

from strategist.ai.lead.dispatch_context import agent_deps_for
from strategist.ai.lead.message_intent import intent_of
from strategist.domain.message_reading import MessageReading, StatedRequest
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_FIRST = "Genes with PF01395 in Aedes aegypti LVP_AGWG."
_SECOND = "Also the obsolete GO:0006486 term."


def _reading() -> MessageReading:
    return MessageReading(effect="new", wants="nothing", read_by="model")


def test_the_frame_holds_every_term_the_request_named_until_set_aside() -> None:
    state = pipeline_state("vectorbase", user_prompt=_SECOND)
    first = StatedRequest(named_terms=["PF01395"])
    second = StatedRequest(named_terms=["GO:0006486", "PF01395"])
    state.domain.record_intent(intent_of(_reading(), first), request_text=_FIRST)
    state.domain.record_intent(intent_of(_reading(), second), request_text=_SECOND)

    handed = agent_deps_for(lead_deps(state), call_id="t1").agent_state
    state.domain.set_the_request_aside()

    assert (handed.named_terms, state.domain.named_terms) == (
        ["PF01395", "GO:0006486"],
        [],
    )


def test_the_frame_takes_obsolete_terms_once_any_message_asked_for_them() -> None:
    state = pipeline_state("plasmodb", user_prompt=_SECOND)
    asked = StatedRequest(wants_obsolete_terms=True)
    state.domain.record_intent(intent_of(_reading(), asked), request_text=_SECOND)
    state.domain.record_intent(
        intent_of(_reading(), StatedRequest()), request_text=_FIRST
    )

    handed = agent_deps_for(lead_deps(state), call_id="t1").agent_state
    state.domain.set_the_request_aside()

    assert (handed.wants_obsolete_terms, state.domain.wants_obsolete_terms) == (
        True,
        False,
    )
