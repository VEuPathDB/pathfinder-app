from __future__ import annotations

from typing import Any
from uuid import uuid4

from assistant_core.graph.stream_events import (
    background_task_started_event,
    tool_summary_event,
)
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    TextStartChunk,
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


def _lines(
    written: list[dict[str, Any]],
) -> list[tuple[str, str | None, str | None, str]]:
    [part] = written
    lines = WorkLines.model_validate(part["data"]).lines
    return [(line.action, line.result, line.reason, line.status) for line in lines]


def test_a_summary_said_before_the_output_settles_with_it() -> None:
    log = WorkLog()
    log.saw(
        _wire(
            ToolInputAvailableChunk(
                tool_call_id="c1",
                tool_name="probe_search",
                input={"searchName": "A", "reason": "to size it"},
            )
        )
    )
    said = log.saw(
        _wire(
            tool_summary_event(
                tool_call_id="c1",
                action="Searched PlasmoDB: Genes with a signal peptide",
                result="No genes",
                status="empty",
            )
        )
    )

    settled = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="0")))

    assert (said, _lines(settled)) == (
        [],
        [
            (
                "Searched PlasmoDB: Genes with a signal peptide",
                "No genes",
                "to size it",
                "empty",
            )
        ],
    )


def test_a_running_call_names_its_target_from_its_arguments() -> None:
    log = WorkLog()

    shown = log.saw(
        _wire(
            ToolInputAvailableChunk(
                tool_call_id="c1",
                tool_name="lookup_phyletic_codes",
                input={"query": "Plasmodium", "reason": "Find clade code"},
            )
        )
    )

    assert _lines(shown) == [
        (
            "Looking up species codes for a taxon: Plasmodium",
            None,
            "Find clade code",
            "running",
        )
    ]


def test_generic_search_lookup_promotes_reason_into_action() -> None:
    log = WorkLog()
    _called(
        log,
        "c1",
        "search_for_searches",
        {"query": "secretion signalp", "reason": "find secreted proteins"},
    )
    running = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="[]")))

    assert _lines(running) == [("Find secreted proteins", None, None, "ok")]


def test_smart_apostrophes_in_tool_reason_stay_intact() -> None:
    log = WorkLog()
    _called(
        log,
        "c1",
        "probe_search",
        {
            "searchName": "A",
            "reason": f"I{chr(0x2019)}m checking localization searches before combining",
        },
    )
    running = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="0")))

    assert _lines(running) == [
        (
            "Checked searches",
            None,
            "I'm checking localization searches before combining",
            "ok",
        )
    ]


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
        (
            "Waiting for your answer before removing a step",
            None,
            "to drop it",
            "waiting",
        )
    ]


def test_one_part_id_carries_every_update_of_a_group() -> None:
    log = WorkLog()
    first = log.saw(
        _wire(
            ToolInputAvailableChunk(tool_call_id="c1", tool_name="read_genes", input={})
        )
    )
    second = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="")))

    assert [part["id"] for part in [*first, *second]] == [
        "work-lines-c1",
        "work-lines-c1",
    ]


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


def test_each_read_of_the_strategy_keeps_its_own_line() -> None:
    log = WorkLog()
    _called(log, "c1", "get_strategy", {})
    log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="s")))
    _called(log, "c2", "get_strategy", {"summary_only": True})

    shown = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="s")))

    assert _lines(shown) == [
        ("Read the strategy", None, None, "ok"),
        ("Read the strategy", None, None, "ok"),
    ]


def test_a_call_the_researcher_declined_reads_as_declined() -> None:
    log = WorkLog()
    _called(log, "c1", "delete_step", {"step_id": "s2", "reason": "to drop it"})

    shown = log.saw(_wire(ToolOutputDeniedChunk(tool_call_id="c1")))

    assert _lines(shown) == [("Remove a step", "Declined", "to drop it", "declined")]


def test_a_call_refused_at_its_arguments_keeps_its_own_line() -> None:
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
    assert [
        (line.action, line.status, line.call_ids)
        for line in WorkLines.model_validate(part["data"]).lines
    ] == [
        ("Build the strategy", "corrected", ["c1"]),
        ("Built the strategy", "ok", ["c2"]),
    ]


def _ran(log: WorkLog, call_id: str, tool: str) -> list[dict[str, Any]]:
    _called(log, call_id, tool, {})
    return log.saw(_wire(ToolOutputAvailableChunk(tool_call_id=call_id, output="")))


def _talked(log: WorkLog) -> list[dict[str, Any]]:
    return log.saw(_wire(TextStartChunk(id="t1")))


def _groups(written: list[dict[str, Any]]) -> dict[str, list[tuple[str, str]]]:
    return {
        part["id"]: [
            (line.action, line.status)
            for line in WorkLines.model_validate(part["data"]).lines
        ]
        for part in written
    }


def test_talk_between_calls_opens_a_new_group() -> None:
    log = WorkLog()
    first = _ran(log, "c1", "get_strategy")
    _talked(log)
    _called(log, "c2", "probe_search", {"searchName": "A"})
    second = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="0")))

    assert _groups([*first, *second]) == {
        "work-lines-c1": [("Read the strategy", "ok")],
        "work-lines-c2": [("Checked searches", "ok")],
    }


def test_a_read_before_talk_stays_above_the_talk() -> None:
    log = WorkLog()
    first = _ran(log, "c1", "get_strategy")
    _talked(log)
    _called(log, "c2", "delete_step", {"step_id": "s2"})
    second = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="")))

    assert (_groups(first), _groups(second)) == (
        {"work-lines-c1": [("Read the strategy", "ok")]},
        {"work-lines-c2": [("Removed a step", "ok")]},
    )


def test_text_first_opens_no_empty_group() -> None:
    log = WorkLog()

    talked = _talked(log)
    ran = _ran(log, "c1", "get_strategy")

    assert (talked, list(_groups(ran))) == ([], ["work-lines-c1"])


def test_a_resume_continues_the_card_group() -> None:
    parked = WorkLog()
    _ran(parked, "c1", "get_strategy")
    _called(parked, "c2", "delete_step", {"step_id": "s2"})
    asked = parked.saw(
        _wire(ToolApprovalRequestChunk(approval_id="a1", tool_call_id="c2"))
    )
    resumed = WorkLog()
    _called(resumed, "c2", "delete_step", {"step_id": "s2"})

    declined = resumed.saw(_wire(ToolOutputDeniedChunk(tool_call_id="c2")))

    assert (_groups(asked), _groups(declined)) == (
        {
            "work-lines-c1": [("Read the strategy", "ok")],
            "work-lines-c2": [
                ("Waiting for your answer before removing a step", "waiting")
            ],
        },
        {"work-lines-c2": [("Remove a step", "declined")]},
    )


def test_a_task_left_running_keeps_a_group_its_completion_turn_reopens() -> None:
    parked = WorkLog()
    _called(parked, "c1", "run_control_tests_on_step", {"step_id": "s1"})
    _called(parked, "c2", "get_strategy", {})
    parked.saw(
        _wire(
            background_task_started_event(
                task_id=uuid4(),
                tool_name="run_control_tests_on_step",
                estimated_duration_seconds=30,
            )
        )
    )

    left = parked.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="")))

    assert _groups(left) == {
        "work-lines-c1": [("Testing a step on controls", "running")],
        "work-lines-c2": [("Read the strategy", "ok")],
    }


def test_a_question_to_the_researcher_makes_no_line_and_keys_no_group() -> None:
    log = WorkLog()
    _called(log, "c1", "consult_user", {"questions": []})
    asked = log.saw(
        _wire(ToolApprovalRequestChunk(approval_id="a1", tool_call_id="c1"))
    )
    answered = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="")))

    after = _ran(log, "c2", "get_strategy")

    assert (asked, answered, _groups(after)) == (
        [],
        [],
        {"work-lines-c2": [("Read the strategy", "ok")]},
    )


def test_calls_parked_across_talk_wait_in_one_group() -> None:
    log = WorkLog()
    _called(log, "c1", "run_control_tests_on_step", {"step_id": "s1"})
    _talked(log)
    _called(log, "c2", "run_control_tests_on_step", {"step_id": "s2"})

    parked = log.saw(
        _wire(
            background_task_started_event(
                task_id=uuid4(),
                tool_name="run_control_tests_on_step",
                estimated_duration_seconds=30,
            )
        )
    )

    assert _groups(parked) == {
        "work-lines-c1": [
            ("Testing a step on controls", "running"),
            ("Testing a step on controls", "running"),
        ],
        "work-lines-c2": [],
    }


def _resumed_denial(call_id: str) -> list[dict[str, Any]]:
    resumed = WorkLog()
    _called(resumed, call_id, "delete_step", {"step_id": "s2"})
    return resumed.saw(_wire(ToolOutputDeniedChunk(tool_call_id=call_id)))


_SIBLING_KEPT: dict[str, list[tuple[str, str]]] = {
    "work-lines-c1": [("Waiting for your answer before removing a step", "waiting")],
    "work-lines-c2": [("Read the strategy", "ok")],
}
_CARD_DECLINED: dict[str, list[tuple[str, str]]] = {
    "work-lines-c1": [("Remove a step", "declined")]
}


def test_a_sibling_that_ran_after_the_card_asked_keeps_its_line() -> None:
    parked = WorkLog()
    _called(parked, "c1", "delete_step", {"step_id": "s2"})
    _called(parked, "c2", "get_strategy", {})
    asked = parked.saw(
        _wire(ToolApprovalRequestChunk(approval_id="a1", tool_call_id="c1"))
    )
    ran = parked.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c2", output="")))

    assert (_groups([*asked, *ran]), _groups(_resumed_denial("c1"))) == (
        _SIBLING_KEPT,
        _CARD_DECLINED,
    )


def test_a_sibling_that_ran_before_the_card_asked_keeps_its_line() -> None:
    parked = WorkLog()
    _called(parked, "c1", "delete_step", {"step_id": "s2"})
    _ran(parked, "c2", "get_strategy")

    asked = parked.saw(
        _wire(ToolApprovalRequestChunk(approval_id="a1", tool_call_id="c1"))
    )

    assert (_groups(asked), _groups(_resumed_denial("c1"))) == (
        _SIBLING_KEPT,
        _CARD_DECLINED,
    )


def test_a_number_in_a_reason_stays_the_reason_and_the_result_is_the_tools() -> None:
    log = WorkLog()
    _called(
        log,
        "c1",
        "probe_search",
        {"searchName": "A", "reason": "Find 3D7 and falciparum strain codes"},
    )
    log.saw(
        _wire(
            tool_summary_event(
                tool_call_id="c1",
                action="Searched PlasmoDB: Genes by taxon",
                result="5,318 genes",
                status="ok",
            )
        )
    )

    shown = log.saw(_wire(ToolOutputAvailableChunk(tool_call_id="c1", output="5318")))

    assert _lines(shown) == [
        (
            "Searched PlasmoDB: Genes by taxon",
            "5,318 genes",
            "Find 3D7 and falciparum strain codes",
            "ok",
        )
    ]


def test_a_reason_longer_than_a_line_is_cut_to_a_line() -> None:
    log = WorkLog()
    _called(log, "c1", "delete_step", {"step_id": "s2", "reason": "to drop " * 50})

    shown = log.saw(_wire(ToolOutputDeniedChunk(tool_call_id="c1")))

    [(_, _, reason, _)] = _lines(shown)
    said = reason or ""
    assert (
        len(said) <= 350,
        said.endswith("..."),
        said.startswith("to drop to drop"),
    ) == (True, True, True)


def test_a_reason_that_is_not_text_shows_no_reason() -> None:
    log = WorkLog()
    _called(log, "c1", "delete_step", {"step_id": "s2", "reason": 479})

    shown = log.saw(_wire(ToolOutputDeniedChunk(tool_call_id="c1")))

    assert _lines(shown) == [("Remove a step", "Declined", None, "declined")]
