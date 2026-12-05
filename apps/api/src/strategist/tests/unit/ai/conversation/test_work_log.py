from __future__ import annotations

from typing import Any

from assistant_core.graph.stream_events import tool_summary_event
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    ToolApprovalRequestChunk,
    ToolInputAvailableChunk,
    ToolInputErrorChunk,
    ToolOutputAvailableChunk,
    ToolOutputDeniedChunk,
)

from strategist.ai.conversation.work_log import WorkLog
from strategist.domain.work_lines import WorkLines


def _wire(chunk: BaseChunk) -> dict[str, Any]:
    return chunk.model_dump(by_alias=True, mode="json", exclude_none=True)


def _lines(written: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    [part] = written
    lines = WorkLines.model_validate(part["data"]).lines
    return [(line.facts, line.reason, line.status) for line in lines]


def test_a_summary_said_before_the_output_keeps_its_status() -> None:
    log = WorkLog()
    log.saw(
        _wire(
            ToolInputAvailableChunk(
                tool_call_id="c1",
                tool_name="count_search",
                input={"searchName": "A", "reason": "to size it"},
            )
        )
    )
    said = log.saw(
        _wire(tool_summary_event(tool_call_id="c1", summary="No genes", status="empty"))
    )

    unchanged = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="0")))

    assert (_lines(said), unchanged) == ([("No genes", "to size it", "empty")], [])


def test_a_call_waiting_on_the_researcher_reads_as_waiting() -> None:
    log = WorkLog()
    log.saw(
        _wire(
            ToolInputAvailableChunk(
                tool_call_id="c1",
                tool_name="delete_step",
                input={"reason": "to drop it"},
            )
        )
    )

    shown = log.saw(
        _wire(ToolApprovalRequestChunk(approval_id="a1", tool_call_id="c1"))
    )

    assert _lines(shown) == [
        ("Waiting for your answer before removing a step", "to drop it", "waiting")
    ]


def test_one_part_id_carries_every_update_of_a_turn() -> None:
    log = WorkLog()
    first = log.saw(
        _wire(
            ToolInputAvailableChunk(
                tool_call_id="c1", tool_name="read_gene_record", input={}
            )
        )
    )
    second = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="")))

    assert [part["id"] for part in [*first, *second]] == [log.part_id, log.part_id]


def test_a_tool_with_no_effect_and_any_other_part_are_not_lines() -> None:
    log = WorkLog()

    assert [
        log.saw(
            {
                "type": "tool-input-available",
                "toolCallId": "c1",
                "toolName": "think",
                "input": {},
            }
        ),
        log.saw({"type": "text-delta", "id": "t", "delta": "Look"}),
    ] == [[], []]


def _called(log: WorkLog, call_id: str, tool: str, args: dict[str, Any]) -> None:
    log.saw(
        _wire(ToolInputAvailableChunk(tool_call_id=call_id, tool_name=tool, input=args))
    )


def test_two_reads_of_the_strategy_make_one_read() -> None:
    log = WorkLog()
    _called(log, "c1", "get_strategy", {})
    log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="s")))
    _called(log, "c2", "get_strategy", {"summary_only": True})

    shown = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="s")))

    assert _lines(shown) == [("Read the strategy", "", "ok")]


def test_a_call_the_researcher_declined_reads_as_declined() -> None:
    log = WorkLog()
    _called(log, "c1", "delete_step", {"step_id": "s2", "reason": "to drop it"})

    shown = log.saw(_wire(ToolOutputDeniedChunk(tool_call_id="c1")))

    assert _lines(shown) == [("Declined: removed a step", "to drop it", "declined")]


def test_a_call_refused_at_its_arguments_folds_into_the_action_after_it() -> None:
    log = WorkLog()
    log.saw(
        _wire(
            ToolInputErrorChunk(
                tool_call_id="c1",
                tool_name="build_strategy",
                input="{not json",
                error_text="Invalid JSON",
            )
        )
    )
    _called(log, "c2", "build_strategy", {"root": {}, "reason": "to answer"})

    shown = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="s")))

    [part] = shown
    [line] = WorkLines.model_validate(part["data"]).lines
    assert (line.facts, line.status, line.call_ids) == (
        "Built the strategy",
        "ok",
        ["c1", "c2"],
    )
