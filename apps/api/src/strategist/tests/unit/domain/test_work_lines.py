from __future__ import annotations

from typing import Any

import pytest

from strategist.domain.work_lines import (
    CallSummary,
    ToolWords,
    WorkCall,
    WorkLine,
    WorkLines,
)

_SEARCH_LOOKUP = ToolWords(
    verb="Looked up", one="a search", noun="search", many="searches", base="Look up"
)
_PARAMS = ToolWords(
    verb="Read",
    one="the values of a search",
    noun="the values of a search",
    many="searches' values",
    base="Read",
)
_RECORD = ToolWords(
    verb="Read",
    one="a gene record",
    noun="gene record",
    many="gene records",
    doing="Reading",
    base="Read",
    named_by="gene_id",
)
_BUILD = ToolWords(
    verb="Built",
    one="the strategy",
    noun="the strategy",
    many="strategies",
    doing="Building",
    base="Build",
)
_COUNT = ToolWords(
    verb="Counted",
    one="a search",
    noun="search",
    many="searches",
    doing="Counting",
    base="Count",
)
_REMOVE = ToolWords(
    verb="Removed",
    one="a step",
    noun="step",
    many="steps",
    doing="Removing",
    base="Remove",
)


def _told(action: str, result: str | None = None) -> CallSummary:
    return CallSummary(action=action, result=result)


def _said(line: WorkLine) -> tuple[str, str | None, str]:
    return (line.action, line.result, line.status)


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
            _COUNT,
            reason="to find secreted candidates",
            summary=_told(
                "Searched PlasmoDB: Genes with a signal peptide", "479 genes"
            ),
            status="ok",
        ),
    ]

    assert WorkLines.of(calls).lines == [
        WorkLine(
            action="Searched PlasmoDB: Genes with a signal peptide",
            result="479 genes",
            reason="to find secreted candidates",
            status="ok",
            lookups="looked up 2 searches, read the values of a search",
            call_ids=["c1", "c2", "c3", "c4"],
        )
    ]


def test_reads_that_lead_to_no_write_group_by_kind() -> None:
    calls = [
        _call(
            "c1", "lookup", _RECORD, summary=_told("Read PF3D7_0100100"), status="ok"
        ),
        _call("c2", "lookup", _SEARCH_LOOKUP, reason="to check", status="ok"),
        _call("c3", "lookup", _RECORD, reason="to compare stages", status="ok"),
        _call("c4", "lookup", _RECORD, status="ok"),
    ]

    assert [
        (line.action, line.result, line.reason, line.call_ids)
        for line in WorkLines.of(calls).lines
    ] == [
        ("Read 3 gene records", None, "to compare stages", ["c1", "c3", "c4"]),
        ("Looked up a search", None, "to check", ["c2"]),
    ]


def test_a_lone_read_says_its_own_action_and_result() -> None:
    told = _told("Read the gene record of PF3D7_0100100", "Kinase, 3 orthologs")
    calls = [_call("c1", "lookup", _RECORD, summary=told, status="ok")]

    assert [(line.action, line.result) for line in WorkLines.of(calls).lines] == [
        ("Read the gene record of PF3D7_0100100", "Kinase, 3 orthologs")
    ]


def test_an_action_with_no_summary_says_what_it_did() -> None:
    calls = [_call("c1", "action", _COUNT, status="ok")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Counted a search", None, "ok")
    ]


def test_an_action_still_running_says_what_it_is_doing() -> None:
    told = _told("Searched PlasmoDB: Genes by taxon", "12 genes")
    calls = [_call("c1", "action", _COUNT, summary=told)]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Counting a search", None, "running")
    ]


def test_a_running_call_names_the_target_its_arguments_name() -> None:
    calls = [_call("c1", "lookup", _RECORD, named="PF3D7_0100100")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Reading a gene record: PF3D7_0100100", None, "running")
    ]


def test_a_target_is_named_by_the_argument_its_words_name() -> None:
    assert [
        _RECORD.named_in({"gene_id": "PF3D7_0100100", "reason": "to see"}),
        _RECORD.named_in({"reason": "to see"}),
        _RECORD.named_in({"gene_id": 3}),
        _BUILD.named_in({"gene_id": "PF3D7_0100100"}),
    ] == ["PF3D7_0100100", None, None, None]


def test_an_action_waiting_on_the_researcher_says_what_it_waits_on() -> None:
    calls = [_call("c1", "action", _BUILD, status="waiting")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Waiting for your answer before building the strategy", None, "waiting")
    ]


def test_the_question_of_a_waiting_card_leaves_it_waiting() -> None:
    call = _call("c1", "action", _BUILD, status="waiting")

    assert call.said(_told("Asked to replace it"), "ok").status == "waiting"


def test_a_refused_attempt_folds_into_the_action_that_follows() -> None:
    calls = [
        _call("c1", "action", _BUILD, status="corrected"),
        _call(
            "c2",
            "action",
            _BUILD,
            summary=_told("Built Secreted kinases", "2 steps, 479 genes"),
            status="ok",
        ),
    ]

    assert WorkLines.of(calls).lines == [
        WorkLine(
            action="Built Secreted kinases",
            result="2 steps, 479 genes",
            status="ok",
            call_ids=["c1", "c2"],
        )
    ]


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
        call.settled_as("ok").said(_told("Built Secreted kinases"), "warn").status,
    ] == ["running", "ok", "warn"]


def test_a_read_line_counts_only_the_reads_that_returned() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, status="ok"),
        _call("c2", "lookup", _RECORD, status="failed"),
        _call("c3", "lookup", _RECORD, status="corrected"),
    ]

    assert [(*_said(line), line.call_ids) for line in WorkLines.of(calls).lines] == [
        ("Read 1 gene record", None, "ok", ["c1", "c2", "c3"])
    ]


def test_two_reads_of_one_target_count_once() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, target="PF3D7_0100100", status="ok"),
        _call("c2", "lookup", _RECORD, target="PF3D7_0100100", status="ok"),
        _call("c3", "lookup", _RECORD, target="PF3D7_0200200", status="ok"),
    ]

    assert [line.action for line in WorkLines.of(calls).lines] == [
        "Read 2 gene records"
    ]


def test_a_failed_action_nothing_covers_says_it_did_not_finish() -> None:
    calls = [_call("c1", "action", _BUILD, status="failed")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Build the strategy", "Did not finish", "failed")
    ]


def test_a_declined_action_says_it_was_declined() -> None:
    calls = [_call("c1", "action", _REMOVE, status="declined")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Remove a step", "Declined", "declined")
    ]


def test_a_missed_call_keeps_its_base_form_whatever_its_summary_said() -> None:
    told = _told("count_search", "The arguments did not match")
    calls = [
        _call("c1", "lookup", _RECORD, summary=told, status="corrected"),
        _call("c2", "action", _REMOVE, summary=told, status="failed"),
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Remove a step", "The arguments did not match", "failed"),
    ]
    assert [_said(line) for line in WorkLines.of(calls[:1]).lines] == [
        ("Read a gene record", "The arguments did not match", "corrected"),
    ]


@pytest.mark.parametrize(
    ("status", "said"),
    [
        ("declined", "Declined"),
        ("failed", "Did not finish"),
    ],
)
def test_a_missed_action_keeps_its_line_when_another_follows(
    status: Any, said: str
) -> None:
    calls = [
        _call("c1", "lookup", _SEARCH_LOOKUP, status="ok"),
        _call("c2", "action", _BUILD, status=status),
        _call("c3", "lookup", _RECORD, status="ok"),
        _call(
            "c4",
            "action",
            _COUNT,
            summary=_told("Searched PlasmoDB: Genes by taxon", "5,312 genes"),
            status="ok",
        ),
    ]

    assert [
        (*_said(line), line.lookups, line.call_ids)
        for line in WorkLines.of(calls).lines
    ] == [
        ("Build the strategy", said, status, "looked up a search", ["c1", "c2"]),
        (
            "Searched PlasmoDB: Genes by taxon",
            "5,312 genes",
            "ok",
            "read a gene record",
            ["c3", "c4"],
        ),
    ]


def test_reads_that_all_missed_say_how_many() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, target="a", status="failed"),
        _call("c2", "lookup", _RECORD, target="b", status="failed"),
        _call("c3", "lookup", _RECORD, target="c", status="failed"),
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Read 3 gene records", "Did not finish", "failed")
    ]


def test_a_repeated_check_of_one_target_says_the_count() -> None:
    calls = [
        _call("c1", "lookup", _RECORD, target="a", status="ok"),
        _call("c2", "lookup", _RECORD, target="a", status="ok"),
    ]

    assert [line.action for line in WorkLines.of(calls).lines] == ["Read 1 gene record"]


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

    assert [line.action for line in WorkLines.of(calls).lines] == [
        "Read 2 gene records"
    ]


def test_a_card_asked_after_its_question_waits() -> None:
    call = _call("c1", "action", _BUILD).said(_told("Asked to replace it"), "ok")

    assert call.settled_as("waiting").status == "waiting"


def test_a_lookup_still_running_says_what_it_is_reading() -> None:
    alone = [_call("c1", "lookup", _RECORD, target="a")]
    grouped = [
        _call("c1", "lookup", _RECORD, target="a", status="ok"),
        _call("c2", "lookup", _RECORD, target="b"),
    ]

    assert [
        [_said(line) for line in WorkLines.of(calls).lines]
        for calls in (alone, grouped)
    ] == [
        [("Reading a gene record", None, "running")],
        [("Reading 2 gene records", None, "running")],
    ]


def test_the_question_of_a_card_never_reads_as_done() -> None:
    asked = _call("c1", "action", _BUILD).said(_told("Asked to replace it"), "ok")

    assert [_said(line) for line in WorkLines.of([asked]).lines] == [
        ("Building the strategy", None, "running")
    ]


@pytest.mark.parametrize("status", ["ok", "declined", "failed", "corrected"])
def test_a_request_reopens_no_settled_call(status: Any) -> None:
    call = _call("c1", "action", _BUILD, status=status)

    assert call.settled_as("waiting").status == status


def test_a_declined_card_stays_declined_whatever_its_question_said() -> None:
    asked = _call("c1", "action", _BUILD).said(_told("Asked to replace it"), "ok")

    assert asked.settled_as("waiting").settled_as("declined").status == "declined"


_CHECK = ToolWords(
    verb="Checked",
    one="the strategy",
    noun="strategy",
    many="strategies",
    by=(),
    doing="Checking",
    base="Check",
)


def test_a_check_run_again_says_what_the_last_run_found() -> None:
    against = "Checked the strategy against the request"
    calls = [
        _call(
            "c1",
            "lookup",
            _CHECK,
            target="[]",
            summary=_told(against, "2 mismatches with the request"),
            status="warn",
        ),
        _call(
            "c2",
            "lookup",
            _CHECK,
            target="[]",
            summary=_told(against, "Matches the request"),
            status="ok",
        ),
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Checked the strategy", "Matches the request", "ok")
    ]
