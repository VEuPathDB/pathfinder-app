from __future__ import annotations

from typing import Any

from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    ReasoningDeltaChunk,
    ReasoningEndChunk,
    ReasoningStartChunk,
    TextStartChunk,
    ToolInputAvailableChunk,
    ToolInputStartChunk,
    ToolOutputAvailableChunk,
)

from strategist.ai.conversation.work_log import WorkLog
from strategist.domain.work_lines import WorkLines


def _wire(chunk: BaseChunk) -> dict[str, Any]:
    return chunk.model_dump(by_alias=True, mode="json", exclude_none=True)


def _talked(log: WorkLog) -> list[dict[str, Any]]:
    return log.saw(_wire(TextStartChunk(id="t1")))


def _done(log: WorkLog, call_id: str, tool: str) -> list[dict[str, Any]]:
    called = log.saw(
        _wire(ToolInputAvailableChunk(tool_call_id=call_id, tool_name=tool, input={}))
    )
    return [
        *called,
        *log.saw(_wire(ToolOutputAvailableChunk(tool_call_id=call_id, output=""))),
    ]


def _thought(log: WorkLog, reasoning_id: str, text: str) -> list[dict[str, Any]]:
    start = ReasoningStartChunk(id=reasoning_id)
    deltas = [ReasoningDeltaChunk(id=reasoning_id, delta=text)] if text else []
    end = ReasoningEndChunk(id=reasoning_id)
    return [part for chunk in [start, *deltas, end] for part in log.saw(_wire(chunk))]


def _drawn(written: list[dict[str, Any]]) -> dict[str, list[tuple[str, list[str]]]]:
    last = {part["id"]: part for part in written}
    return {
        part_id: [
            (line.action, line.call_ids)
            for line in WorkLines.model_validate(part["data"]).lines
        ]
        for part_id, part in last.items()
    }


def test_each_call_draws_between_the_thoughts_around_it() -> None:
    log = WorkLog()
    written = [
        *_thought(log, "r1", "**Building a strategy for records**"),
        *_done(log, "c1", "list_columns"),
        *_thought(log, "r2", "**Searching for gene patterns**"),
        *_done(log, "c2", "search_for_searches"),
        *_thought(log, "r3", "**Looking into ortholog patterns**"),
        *_done(log, "c3", "build_strategy"),
    ]

    assert _drawn(written) == {
        "work-lines-c1": [("Listed the columns of records or a step", ["c1"])],
        "work-lines-c2": [("Searched available searches", ["c2"])],
        "work-lines-c3": [("Built the strategy", ["c3"])],
    }


def test_a_thought_after_an_action_opens_the_next_group() -> None:
    log = WorkLog()
    written = [
        *_done(log, "c1", "build_strategy"),
        *_thought(log, "r1", "**Evaluating strategy parameters**"),
        *_done(log, "c2", "check_strategy"),
        *_done(log, "c3", "export_result"),
    ]

    assert _drawn(written) == {
        "work-lines-c1": [("Built the strategy", ["c1"])],
        "work-lines-c2": [
            ("Checked the strategy", ["c2"]),
            ("Exported a file", ["c3"]),
        ],
    }


def test_reads_no_action_follows_stay_where_they_ran() -> None:
    log = WorkLog()
    written = [
        *_done(log, "c1", "list_columns"),
        *_thought(log, "r1", "**Searching for gene patterns**"),
        *_done(log, "c2", "search_for_searches"),
        *_talked(log),
    ]

    assert _drawn(written) == {
        "work-lines-c1": [("Listed the columns of records or a step", ["c1"])],
        "work-lines-c2": [("Searched available searches", ["c2"])],
    }


def test_a_thought_with_no_text_keeps_the_group() -> None:
    log = WorkLog()
    written = [
        *_done(log, "c1", "list_columns"),
        *_thought(log, "r1", ""),
        *_done(log, "c2", "build_strategy"),
    ]

    assert _drawn(written) == {
        "work-lines-c1": [
            ("Listed the columns of records or a step", ["c1"]),
            ("Built the strategy", ["c2"]),
        ],
    }


def test_interleaved_thinking_before_each_call_keeps_stream_order() -> None:
    log = WorkLog()
    written: list[dict[str, Any]] = []
    for call_id, tool in [("toolu_1", "build_strategy"), ("toolu_2", "export_result")]:
        written += _thought(log, f"r-{call_id}", "I will check the step first.")
        written += log.saw(
            _wire(ToolInputStartChunk(tool_call_id=call_id, tool_name=tool))
        )
        written += _done(log, call_id, tool)

    assert _drawn(written) == {
        "work-lines-toolu_1": [("Built the strategy", ["toolu_1"])],
        "work-lines-toolu_2": [("Exported a file", ["toolu_2"])],
    }
