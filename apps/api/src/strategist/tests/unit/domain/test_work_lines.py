from __future__ import annotations

from typing import Any

import pytest

from strategist.domain.work_lines import ToolWords, WorkCall, WorkLine, WorkLines

_SEARCH_LOOKUP = ToolWords(
    verb="Looked up", one="a search", noun="search", many="searches"
)
_PARAMS = ToolWords(
    verb="Read",
    one="the values of a search",
    noun="the values of a search",
    many="searches' values",
)
_RECORD = ToolWords(
    verb="Read",
    one="a gene record",
    noun="gene record",
    many="gene records",
    doing="Reading",
)
_BUILD = ToolWords(
    verb="Built",
    one="the strategy",
    noun="the strategy",
    many="strategies",
    doing="Building",
)
_COUNT = ToolWords(
    verb="Counted", one="a search", noun="search", many="searches", doing="Counting"
)
_ROWS = ToolWords(
    verb="Offered", one="next steps", noun="next steps", many="next steps"
)


def _call(call_id: str, role: Any, words: ToolWords, **said: Any) -> WorkCall:
    return WorkCall(call_id=call_id, role=role, words=words, **said)


def test_the_lookups_before_a_write_fold_into_its_line() -> None:
    calls = [
        _call("c1", "lookup", _SEARCH_LOOKUP, status="ok"),
        _call("c2", "lookup", _SEARCH_LOOKUP, status="ok"),
        _call("c3", "lookup", _PARAMS, status="ok"),
        _call(
            "c4",
            "action",
            _BUILD,
            reason="to find secreted candidates",
            summary="Built Genes with a signal peptide, 479 genes",
            status="ok",
        ),
    ]

    assert WorkLines.of(calls).lines == [
        WorkLine(
            facts="Built Genes with a signal peptide, 479 genes",
            reason="to find secreted candidates",
            status="ok",
            lookups="looked up 2 searches, read the values of a search",
            call_ids=["c1", "c2", "c3", "c4"],
        )
    ]


def test_reads_that_lead_to_no_write_group_by_kind() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, summary="PF3D7_0100100", status="ok"),
        _call("c2", "lookup", _SEARCH_LOOKUP, reason="to check", status="ok"),
        _call("c3", "lookup", _RECORD, reason="to compare stages", status="ok"),
        _call("c4", "lookup", _RECORD, status="ok"),
    ]

    assert [
        (line.facts, line.reason, line.call_ids) for line in WorkLines.of(calls).lines
    ] == [
        ("Read 3 gene records", "to compare stages", ["c1", "c3", "c4"]),
        ("Looked up a search", "to check", ["c2"]),
    ]


def test_a_lone_read_says_its_own_summary() -> None:
    calls = [_call("c1", "lookup", _RECORD, summary="PF3D7_0100100", status="ok")]

    assert [line.facts for line in WorkLines.of(calls).lines] == ["PF3D7_0100100"]


def test_an_action_with_no_summary_says_what_it_did() -> None:
    calls = [_call("c1", "action", _COUNT, status="ok")]

    assert [(line.facts, line.status) for line in WorkLines.of(calls).lines] == [
        ("Counted a search", "ok")
    ]


def test_an_action_still_running_says_what_it_is_doing() -> None:
    calls = [_call("c1", "action", _COUNT, summary="Counted 12 genes")]

    assert [(line.facts, line.status) for line in WorkLines.of(calls).lines] == [
        ("Counting a search", "running")
    ]


def test_an_action_waiting_on_the_researcher_says_what_it_waits_on() -> None:
    calls = [_call("c1", "action", _BUILD, status="waiting")]

    assert [(line.facts, line.status) for line in WorkLines.of(calls).lines] == [
        ("Waiting for your answer before building the strategy", "waiting")
    ]


def test_the_question_of_a_waiting_card_leaves_it_waiting() -> None:
    call = _call("c1", "action", _BUILD, status="waiting")

    assert call.said("Replace the strategy?", "ok").status == "waiting"


def test_a_refused_attempt_folds_into_the_action_that_follows() -> None:
    calls = [
        _call("c1", "action", _BUILD, status="corrected"),
        _call("c2", "action", _BUILD, summary="Built 2 steps", status="ok"),
    ]

    assert WorkLines.of(calls).lines == [
        WorkLine(facts="Built 2 steps", status="ok", call_ids=["c1", "c2"])
    ]


def test_a_question_to_the_researcher_makes_no_line() -> None:
    calls = [
        _call("c1", "action", _COUNT, summary="Counted 12 genes", status="ok"),
        _call("c2", "ask", _ROWS, status="ok"),
    ]

    assert [line.call_ids for line in WorkLines.of(calls).lines] == [["c1"]]


def test_a_group_still_running_reads_as_running() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, status="ok"),
        _call("c2", "lookup", _RECORD, status="running"),
    ]

    assert [line.status for line in WorkLines.of(calls).lines] == ["running"]


def test_a_call_is_settled_by_its_outcome() -> None:
    call = _call("c1", "action", _BUILD)

    assert [
        call.status,
        call.settled_as("ok").status,
        call.settled_as("ok").said("Built 2 steps", "warn").status,
    ] == ["running", "ok", "warn"]


def test_a_read_line_counts_only_the_reads_that_returned() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, status="ok"),
        _call("c2", "lookup", _RECORD, status="failed"),
        _call("c3", "lookup", _RECORD, status="corrected"),
    ]

    assert [
        (line.facts, line.status, line.call_ids) for line in WorkLines.of(calls).lines
    ] == [("Read 1 gene record", "ok", ["c1", "c2", "c3"])]


def test_two_reads_of_one_target_count_once() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, target="PF3D7_0100100", status="ok"),
        _call("c2", "lookup", _RECORD, target="PF3D7_0100100", status="ok"),
        _call("c3", "lookup", _RECORD, target="PF3D7_0200200", status="ok"),
    ]

    assert [line.facts for line in WorkLines.of(calls).lines] == ["Read 2 gene records"]


def test_a_failed_action_nothing_covers_says_it_did_not_finish() -> None:
    calls = [_call("c1", "action", _BUILD, status="failed")]

    assert [(line.facts, line.status) for line in WorkLines.of(calls).lines] == [
        ("Did not finish: built the strategy", "failed")
    ]


def test_a_declined_action_says_it_was_declined() -> None:
    calls = [_call("c1", "action", _BUILD, status="declined")]

    assert [(line.facts, line.status) for line in WorkLines.of(calls).lines] == [
        ("Declined: built the strategy", "declined")
    ]


@pytest.mark.parametrize(
    ("status", "said"),
    [
        ("declined", "Declined: built the strategy"),
        ("failed", "Did not finish: built the strategy"),
    ],
)
def test_a_missed_action_keeps_its_line_when_another_follows(
    status: Any, said: str
) -> None:
    calls = [
        _call("c1", "lookup", _SEARCH_LOOKUP, status="ok"),
        _call("c2", "action", _BUILD, status=status),
        _call("c3", "lookup", _RECORD, status="ok"),
        _call("c4", "action", _COUNT, summary="Counted GenesByTaxon", status="ok"),
    ]

    assert [
        (line.facts, line.status, line.lookups, line.call_ids)
        for line in WorkLines.of(calls).lines
    ] == [
        (said, status, "looked up a search", ["c1", "c2"]),
        ("Counted GenesByTaxon", "ok", "read a gene record", ["c3", "c4"]),
    ]


def test_reads_that_all_missed_say_how_many() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, target="a", summary="No a", status="failed"),
        _call("c2", "lookup", _RECORD, target="b", status="failed"),
        _call("c3", "lookup", _RECORD, target="c", status="failed"),
    ]

    assert [line.facts for line in WorkLines.of(calls).lines] == [
        "Did not finish: read 3 gene records"
    ]


def test_a_repeated_check_of_one_target_says_the_count() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, target="a", status="ok"),
        _call("c2", "lookup", _RECORD, target="a", status="ok"),
    ]

    assert [line.facts for line in WorkLines.of(calls).lines] == ["Read 1 gene record"]


def test_a_target_is_read_from_the_arguments_it_names() -> None:
    words = _RECORD.model_copy(update={"by": ("gene_id",)})

    assert [
        words.target_of({"gene_id": "a", "reason": "to see"}),
        words.target_of({"reason": "to see", "gene_id": "a"}),
        words.target_of({"gene_id": "b"}),
        _RECORD.target_of({"gene_id": "a"}),
    ] == ['[["gene_id", "a"]]', '[["gene_id", "a"]]', '[["gene_id", "b"]]', None]


def test_a_call_with_no_target_counts_as_its_own() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, status="ok"),
        _call("c2", "lookup", _RECORD, status="ok"),
    ]

    assert [line.facts for line in WorkLines.of(calls).lines] == ["Read 2 gene records"]


def test_a_card_asked_after_its_question_waits() -> None:
    call = _call("c1", "action", _BUILD).said("Replace the strategy?", "ok")

    assert call.settled_as("waiting").status == "waiting"


def test_a_lookup_still_running_says_what_it_is_reading() -> None:
    alone = [_call("c1", "lookup", _RECORD, target="a")]
    grouped = [
        _call("c1", "lookup", _RECORD, target="a", status="ok"),
        _call("c2", "lookup", _RECORD, target="b"),
    ]

    assert [
        [(line.facts, line.status) for line in WorkLines.of(calls).lines]
        for calls in (alone, grouped)
    ] == [
        [("Reading a gene record", "running")],
        [("Reading 2 gene records", "running")],
    ]


def test_the_question_of_a_card_never_reads_as_done() -> None:
    asked = _call("c1", "action", _BUILD).said("Replace the strategy?", "ok")

    assert [(line.facts, line.status) for line in WorkLines.of([asked]).lines] == [
        ("Building the strategy", "running")
    ]


@pytest.mark.parametrize("status", ["ok", "declined", "failed", "corrected"])
def test_a_request_reopens_no_settled_call(status: Any) -> None:
    call = _call("c1", "action", _BUILD, status=status)

    assert call.settled_as("waiting").status == status


def test_a_declined_card_stays_declined_whatever_its_question_said() -> None:
    asked = _call("c1", "action", _BUILD).said("Replace the strategy?", "ok")

    assert asked.settled_as("waiting").settled_as("declined").status == "declined"
