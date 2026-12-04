from __future__ import annotations

import pytest
from assistant_core.capabilities.repetition_guard import BlockRule, RepetitionBlock
from assistant_core.platform.types import JSONObject

from strategist.devtools.diagnosis import diagnose, refused
from strategist.devtools.models import (
    CapturedToolCall,
    DecodedError,
    RunSummary,
    ToolStatus,
)


def _failed(seq: int, tool: str, errors: list[DecodedError]) -> CapturedToolCall:
    return CapturedToolCall(
        seq=seq,
        tool=tool,
        tool_call_id=f"c{seq}",
        status="failed",
        errors=errors,
        result="boom",
    )


def _call(
    seq: int,
    tool: str,
    status: ToolStatus,
    *,
    args: JSONObject | None = None,
    result: str | None = None,
) -> CapturedToolCall:
    return CapturedToolCall(
        seq=seq,
        tool=tool,
        tool_call_id=f"c{seq}",
        status=status,
        args=args,
        result=result,
    )


def test_detects_validation_catch22_on_same_param() -> None:
    calls = [
        _failed(
            1,
            "create_plan",
            [
                DecodedError(
                    kind="missing_required",
                    search_name="GenesByText",
                    param="document_type",
                ),
            ],
        ),
        _failed(
            2,
            "create_plan",
            [
                DecodedError(
                    kind="unknown_param",
                    search_name="GenesByText",
                    param="document_type",
                ),
            ],
        ),
    ]
    anomalies = diagnose(calls, RunSummary())
    catch22 = [a for a in anomalies if a.kind == "validation_catch_22"]
    assert len(catch22) == 1
    assert "document_type" in catch22[0].message
    assert catch22[0].severity == "critical"
    assert any("create_plan" in e for e in catch22[0].evidence)


def test_detects_loop_on_repeated_tool_failures() -> None:
    calls = [_failed(i, "create_plan", []) for i in range(1, 7)]
    anomalies = diagnose(calls, RunSummary())
    loops = [a for a in anomalies if a.kind == "loop"]
    assert loops
    assert "create_plan" in loops[0].message
    assert loops[0].details["guard_refusals"] == 0


def test_the_loop_says_when_the_repetition_guard_refused_the_call() -> None:
    """A guard refusal is a measured loop, so one is enough to report it."""
    calls = [
        _call(1, "get_strategy", "completed", result="{}"),
        _call(
            2,
            "get_strategy",
            "failed",
            result=RepetitionBlock(
                tool_name="get_strategy",
                count=3,
                escalated=False,
                rule="identical_arguments",
            ).message
            + " get_strategy answered these arguments in call c1, and nothing "
            "has changed since, so it did not run again and cost nothing.",
        ),
    ]

    anomalies = diagnose(calls, RunSummary())

    loops = [a for a in anomalies if a.kind == "loop"]
    assert len(loops) == 1
    assert "repetition guard refused 1 identical call" in loops[0].message
    assert loops[0].details["guard_refusals"] == 1
    assert loops[0].evidence == ["tools/02-get_strategy.json"]


def test_a_retry_and_a_guard_refusal_are_refused_and_an_answer_is_not() -> None:
    repeat = RepetitionBlock(
        tool_name="read_gene_record",
        count=3,
        escalated=False,
        rule="identical_arguments",
    )
    cap = RepetitionBlock(
        tool_name="read_gene_record", count=9, escalated=False, rule="call_cap"
    )
    calls = [
        _failed(1, "frame_problem", []),
        _call(2, "read_gene_record", "completed", result=repeat.message),
        _call(3, "read_gene_record", "completed", result=cap.message),
        _call(4, "read_gene_record", "completed", result="PF3D7_0100100"),
        _call(5, "read_gene_record", "started"),
    ]

    assert [refused(call) for call in calls] == [True, True, True, False, False]


@pytest.mark.parametrize(
    "output",
    [
        "The two calls sent identical arguments to the site.",
        "Paper: Spending the call budget of a cell.",
        "Note: "
        + RepetitionBlock(
            tool_name="read_gene_record", count=9, escalated=False, rule="call_cap"
        ).message,
        "9" * 5000 + " bases. " + "8" * 5000,
    ],
    ids=["repetition words", "cap words", "a quoted answer", "a long digit run"],
)
def test_an_answer_that_holds_the_guards_words_is_not_refused(output: str) -> None:
    assert refused(_call(1, "read_gene_record", "completed", result=output)) is False


@pytest.mark.parametrize("escalated", [False, True])
@pytest.mark.parametrize("rule", ["identical_arguments", "call_cap"])
def test_every_answer_the_guard_gives_is_refused(
    rule: BlockRule, escalated: bool
) -> None:
    block = RepetitionBlock(
        tool_name="count_search", count=12, escalated=escalated, rule=rule
    )

    assert refused(_call(1, "count_search", "completed", result=block.message))


_SERVICE_ERR = (
    "Transient error in get_search_overview: VEuPathDB service error: Request "
    "failed after retries: Server error '500 Internal Server Error' for url "
    "'https://qa.vectorbase.org/.../GenesByRNASeqFoo?expandParams=true'. The service "
    "may be temporarily unavailable. Retrying."
)


def test_detects_repeated_wdk_service_error_on_same_search() -> None:
    calls = [
        _call(
            i,
            "get_search_overview",
            "failed",
            args={"search_name": "GenesByRNASeqFoo"},
            result=_SERVICE_ERR,
        )
        for i in range(1, 4)
    ]
    anomalies = diagnose(calls, RunSummary())
    svc = [a for a in anomalies if a.kind == "wdk_service_error"]
    assert len(svc) == 1
    assert "GenesByRNASeqFoo" in svc[0].message
    assert svc[0].details["count"] == 3
    assert all("get_search_overview" in e for e in svc[0].evidence)


def test_breaker_handled_outage_not_counted_as_retry() -> None:
    directive = (
        "ERROR: SEARCH_UNAVAILABLE\nTOOL: get_search_overview\n"
        "'GenesByRNASeqFoo' returned repeated server errors and is persistently "
        "unavailable: VEuPathDB service error: Server error '500 Internal Server "
        "Error'. Do not call get_search_overview on it again."
    )
    calls = [
        _call(
            i,
            "get_search_overview",
            "failed",
            args={"search_name": "GenesByRNASeqFoo"},
            result=directive,
        )
        for i in range(1, 4)
    ]
    anomalies = diagnose(calls, RunSummary())
    assert not [a for a in anomalies if a.kind == "wdk_service_error"]


def test_single_service_error_below_threshold_not_flagged() -> None:
    calls = [
        _call(
            1,
            "get_search_overview",
            "failed",
            args={"search_name": "GenesByRNASeqFoo"},
            result=_SERVICE_ERR,
        )
    ]
    anomalies = diagnose(calls, RunSummary())
    assert not [a for a in anomalies if a.kind == "wdk_service_error"]


def test_clean_run_has_no_anomalies() -> None:
    calls = [
        CapturedToolCall(seq=1, tool="create_plan", status="completed"),
    ]
    summary = RunSummary(status="ok", tokens=20000)
    assert diagnose(calls, summary) == []
