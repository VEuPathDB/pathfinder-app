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

_SEARCH_LOOKUP = ToolWords(verb="Looked up", one="a search", base="Look up")
_PARAMS = ToolWords(
    verb="Read",
    one="the values of a search",
    base="Read",
)
_RECORD = ToolWords(
    verb="Read",
    one="a gene record",
    doing="Reading",
    base="Read",
    named_by="gene_id",
)
_BUILD = ToolWords(
    verb="Built",
    one="the strategy",
    doing="Building",
    base="Build",
)
_COUNT = ToolWords(
    verb="Counted",
    one="a search",
    doing="Counting",
    base="Count",
)
_REMOVE = ToolWords(
    verb="Removed",
    one="a step",
    doing="Removing",
    base="Remove",
)


def _told(action: str, result: str | None = None) -> CallSummary:
    return CallSummary(action=action, result=result)


def _said(line: WorkLine) -> tuple[str, str | None, str]:
    return (line.action, line.result, line.status)


def _call(call_id: str, words: ToolWords, **said: Any) -> WorkCall:
    return WorkCall(call_id=call_id, words=words, **said)


def test_every_call_before_a_write_keeps_its_own_line_in_order() -> None:
    calls = [
        _call("c1", _SEARCH_LOOKUP, status="ok"),
        _call("c2", _PARAMS, status="ok"),
        _call(
            "c3",
            _COUNT,
            reason="to find secreted candidates",
            summary=_told(
                "Searched PlasmoDB: Genes with a signal peptide", "479 genes"
            ),
            status="ok",
        ),
    ]

    assert WorkLines.of(calls).lines == [
        WorkLine(action="Looked up a search", status="ok", call_ids=["c1"]),
        WorkLine(action="Read the values of a search", status="ok", call_ids=["c2"]),
        WorkLine(
            action="Searched PlasmoDB: Genes with a signal peptide",
            result="479 genes",
            reason="to find secreted candidates",
            status="ok",
            call_ids=["c3"],
        ),
    ]


def test_reads_of_one_kind_stay_separate_lines() -> None:
    calls = [
        _call("c1", _RECORD, summary=_told("Read PF3D7_0100100"), status="ok"),
        _call("c2", _SEARCH_LOOKUP, reason="to check", status="ok"),
        _call("c3", _RECORD, reason="to compare stages", status="ok"),
        _call("c4", _RECORD, status="ok"),
    ]

    assert [
        (line.action, line.reason, line.call_ids) for line in WorkLines.of(calls).lines
    ] == [
        ("Read PF3D7_0100100", None, ["c1"]),
        ("Looked up a search", "to check", ["c2"]),
        ("Read a gene record", "to compare stages", ["c3"]),
        ("Read a gene record", None, ["c4"]),
    ]


def test_a_lone_read_says_its_own_action_and_result() -> None:
    told = _told("Read the gene record of PF3D7_0100100", "Kinase, 3 orthologs")
    calls = [_call("c1", _RECORD, summary=told, status="ok")]

    assert [(line.action, line.result) for line in WorkLines.of(calls).lines] == [
        ("Read the gene record of PF3D7_0100100", "Kinase, 3 orthologs")
    ]


def test_an_action_with_no_summary_says_what_it_did() -> None:
    calls = [_call("c1", _COUNT, status="ok")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Counted a search", None, "ok")
    ]


def test_an_action_still_running_says_what_it_is_doing() -> None:
    told = _told("Searched PlasmoDB: Genes by taxon", "12 genes")
    calls = [_call("c1", _COUNT, summary=told)]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Counting a search", None, "running")
    ]


def test_a_running_call_names_the_target_its_arguments_name() -> None:
    calls = [_call("c1", _RECORD, named="PF3D7_0100100")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Reading a gene record: PF3D7_0100100", None, "running")
    ]


def test_a_target_is_named_by_the_argument_its_words_name() -> None:
    nested = ToolWords(
        verb="Probed",
        one="a search",
        doing="Probing",
        base="Probe",
        named_by="search.label",
    )
    assert [
        _RECORD.named_in({"gene_id": "PF3D7_0100100", "reason": "to see"}),
        _RECORD.named_in({"reason": "to see"}),
        _RECORD.named_in({"gene_id": 3}),
        _BUILD.named_in({"gene_id": "PF3D7_0100100"}),
        nested.named_in({"search": {"label": "Signal peptide"}}),
        nested.named_in({"search": "not-a-mapping"}),
        nested.named_in({"search": {"label": "   "}}),
    ] == ["PF3D7_0100100", None, None, None, "Signal peptide", None, None]


def test_an_action_waiting_on_the_researcher_says_what_it_waits_on() -> None:
    calls = [_call("c1", _BUILD, status="waiting")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Waiting for your answer before building the strategy", None, "waiting")
    ]


def test_the_question_of_a_waiting_card_leaves_it_waiting() -> None:
    call = _call("c1", _BUILD, status="waiting")

    assert call.said(_told("Asked to replace it"), "ok").status == "waiting"


def test_a_refused_attempt_keeps_its_own_line() -> None:
    calls = [
        _call("c1", _BUILD, status="corrected"),
        _call(
            "c2",
            _BUILD,
            summary=_told("Built Secreted kinases", "2 steps, 479 genes"),
            status="ok",
        ),
    ]

    assert WorkLines.of(calls).lines == [
        WorkLine(
            action="Build the strategy",
            result="Did not finish",
            status="corrected",
            call_ids=["c1"],
        ),
        WorkLine(
            action="Built Secreted kinases",
            result="2 steps, 479 genes",
            status="ok",
            call_ids=["c2"],
        ),
    ]


def test_each_line_keeps_the_status_of_its_own_call() -> None:
    calls = [
        _call("c1", _RECORD, status="ok"),
        _call("c2", _RECORD, status="running"),
    ]

    assert [line.status for line in WorkLines.of(calls).lines] == ["ok", "running"]


def test_a_call_is_settled_by_its_outcome() -> None:
    call = _call("c1", _BUILD)

    assert [
        call.status,
        call.settled_as("ok").status,
        call.settled_as("ok").said(_told("Built Secreted kinases"), "warn").status,
    ] == ["running", "ok", "warn"]


def test_a_read_that_missed_keeps_its_own_line() -> None:
    calls = [
        _call("c1", _RECORD, status="ok"),
        _call("c2", _RECORD, status="failed"),
        _call("c3", _RECORD, status="corrected"),
    ]

    assert [(*_said(line), line.call_ids) for line in WorkLines.of(calls).lines] == [
        ("Read a gene record", None, "ok", ["c1"]),
        ("Read a gene record", "Did not finish", "failed", ["c2"]),
        ("Read a gene record", "Did not finish", "corrected", ["c3"]),
    ]


def test_a_failed_action_nothing_covers_says_it_did_not_finish() -> None:
    calls = [_call("c1", _BUILD, status="failed")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Build the strategy", "Did not finish", "failed")
    ]


def test_a_declined_action_says_it_was_declined() -> None:
    calls = [_call("c1", _REMOVE, status="declined")]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Remove a step", "Declined", "declined")
    ]


def test_a_missed_call_keeps_its_base_form_whatever_its_summary_said() -> None:
    told = _told("count_search", "The arguments did not match")
    calls = [
        _call("c1", _RECORD, summary=told, status="corrected"),
        _call("c2", _REMOVE, summary=told, status="failed"),
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Read a gene record", "The arguments did not match", "corrected"),
        ("Remove a step", "The arguments did not match", "failed"),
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
        _call("c1", _SEARCH_LOOKUP, status="ok"),
        _call("c2", _BUILD, status=status),
        _call("c3", _RECORD, status="ok"),
        _call(
            "c4",
            _COUNT,
            summary=_told("Searched PlasmoDB: Genes by taxon", "5,312 genes"),
            status="ok",
        ),
    ]

    assert [(*_said(line), line.call_ids) for line in WorkLines.of(calls).lines] == [
        ("Looked up a search", None, "ok", ["c1"]),
        ("Build the strategy", said, status, ["c2"]),
        ("Read a gene record", None, "ok", ["c3"]),
        ("Searched PlasmoDB: Genes by taxon", "5,312 genes", "ok", ["c4"]),
    ]


def test_a_card_asked_after_its_question_waits() -> None:
    call = _call("c1", _BUILD).said(_told("Asked to replace it"), "ok")

    assert call.settled_as("waiting").status == "waiting"


def test_a_lookup_still_running_says_what_it_is_reading() -> None:
    calls = [
        _call("c1", _RECORD, status="ok"),
        _call("c2", _RECORD),
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Read a gene record", None, "ok"),
        ("Reading a gene record", None, "running"),
    ]


def test_the_question_of_a_card_never_reads_as_done() -> None:
    asked = _call("c1", _BUILD).said(_told("Asked to replace it"), "ok")

    assert [_said(line) for line in WorkLines.of([asked]).lines] == [
        ("Building the strategy", None, "running")
    ]


@pytest.mark.parametrize("status", ["ok", "declined", "failed", "corrected"])
def test_a_request_reopens_no_settled_call(status: Any) -> None:
    call = _call("c1", _BUILD, status=status)

    assert call.settled_as("waiting").status == status


def test_a_declined_card_stays_declined_whatever_its_question_said() -> None:
    asked = _call("c1", _BUILD).said(_told("Asked to replace it"), "ok")

    assert asked.settled_as("waiting").settled_as("declined").status == "declined"


_CHECK = ToolWords(
    verb="Checked",
    one="the strategy",
    doing="Checking",
    base="Check",
)


def test_a_check_run_again_keeps_what_each_run_found() -> None:
    against = "Checked the strategy against the request"
    calls = [
        _call(
            "c1",
            _CHECK,
            summary=_told(against, "2 mismatches with the request"),
            status="warn",
        ),
        _call(
            "c2",
            _CHECK,
            summary=_told(against, "Matches the request"),
            status="ok",
        ),
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        (against, "2 mismatches with the request", "warn"),
        (against, "Matches the request", "ok"),
    ]


def test_a_failed_parameter_read_keeps_its_base_action_and_clear_result() -> None:
    params = ToolWords(
        verb="Read the parameters of",
        one="a search",
        doing="Reading the parameters of",
        base="Read the parameters of",
    )
    msg = 'Assistant requested unknown parameter "bad_param" (not on Text Search)'
    calls = [
        _call(
            "c1",
            params,
            summary=_told("Read the options of bad_param", msg),
            status="failed",
        )
    ]

    assert [_said(line) for line in WorkLines.of(calls).lines] == [
        ("Read the parameters of a search", msg, "failed")
    ]


def test_a_running_call_carries_its_wait_and_drops_it_when_it_settles() -> None:
    waits = WorkCall(call_id="c1", words=_COUNT).waiting_on("Waiting for PlasmoDB")

    assert [
        WorkLine.of(waits).waiting,
        WorkLine.of(waits.settled_as("ok")).waiting,
        WorkLine.of(waits.waiting_on(None)).waiting,
    ] == ["Waiting for PlasmoDB", None, None]
