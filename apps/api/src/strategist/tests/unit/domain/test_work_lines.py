from __future__ import annotations

from typing import Any

from strategist.domain.work_lines import ToolWords, WorkCall, WorkLine, WorkLines

_SEARCH_LOOKUP = ToolWords(verb="Looked up", one="a search", many="searches")
_PARAMS = ToolWords(verb="Read", one="the values of a search", many="searches' values")
_RECORD = ToolWords(verb="Read", one="a gene record", many="gene records")
_BUILD = ToolWords(verb="Built", one="the strategy", many="strategies")
_COUNT = ToolWords(verb="Counted", one="a search", many="searches")
_ROWS = ToolWords(verb="Offered", one="next steps", many="next steps")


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
    calls = [_call("c1", "action", _COUNT, status="running")]

    assert [(line.facts, line.status) for line in WorkLines.of(calls).lines] == [
        ("Counted a search", "running")
    ]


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
