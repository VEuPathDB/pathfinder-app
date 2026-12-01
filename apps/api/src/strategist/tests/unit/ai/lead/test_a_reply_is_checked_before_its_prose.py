"""The rules of the turn contract that read no prose decide a reply before its
prose is written, and deciding charges nothing."""

from __future__ import annotations

from strategist.ai.lead.turn_contract import (
    LeadResponse,
    correct_once,
    reconcile,
    refuses_before_the_prose,
)
from strategist.ai.lead.turn_record import turn_record
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead._turn_contract_cases import (
    AN_ESSAY,
    eda_deps,
    off_topic_deps,
    reading_deps,
    reply,
)


def test_the_reply_is_the_last_field_of_the_answer() -> None:
    assert list(LeadResponse.model_json_schema(by_alias=True)["properties"])[-1] == (
        "prose"
    )


def test_a_structural_mismatch_refuses_the_reply_before_its_prose() -> None:
    deps = eda_deps()

    refused = refuses_before_the_prose(deps, reply(""))

    assert (refused, deps.state.turn_markers.answer_ledger.uses) == (True, ())


def test_a_reply_that_matches_the_turn_is_not_refused() -> None:
    assert refuses_before_the_prose(reading_deps(), reply("")) is False


def test_a_rule_that_reads_the_prose_is_left_to_the_written_reply() -> None:
    deps = off_topic_deps()

    assert [m.kind for m in reconcile(reply(AN_ESSAY), turn_record(deps))] == [
        "off_topic_essay"
    ]
    assert refuses_before_the_prose(deps, reply(AN_ESSAY)) is False


def test_a_rule_the_turn_already_asked_does_not_refuse_again() -> None:
    deps = eda_deps()
    correct_once(run_context_for(deps), reconcile(reply(""), turn_record(deps)))

    assert refuses_before_the_prose(deps, reply("")) is False
