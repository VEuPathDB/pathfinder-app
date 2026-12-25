"""``_drive_graph`` closes a turn the same way whether it is stopped or dies.

The live stream shows a failure from the ``error`` chunk, which no reducer turns
into a part. ``data-turn-failed`` is the durable footprint beside it.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest

from strategist.ai.conversation import turn_failure, turn_runner, turn_title
from strategist.ai.conversation._turn_helpers import DriveResult
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.tests._support.chunk_log import reduce_chunks_to_messages
from strategist.tests.unit.ai.conversation._turn_drive import (
    ERROR_TEXT,
    HalfReplyGraph,
    RaisingGraph,
    RaisingGraphMidToolCall,
    SlowGraph,
    StubWriter,
    ToolThenSleepGraph,
    cancel_after,
    drive,
    stub_writer,
)


@pytest.fixture(autouse=True)
def _no_cancel_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _no_poll(**_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(turn_runner, "watch_for_cancel", _no_poll)


@pytest.mark.asyncio
async def test_drive_graph_cancels_mid_call_when_event_set() -> None:
    cancel_event = asyncio.Event()
    graph = SlowGraph(sleep_for=10.0)
    trigger = asyncio.create_task(cancel_after(cancel_event, 0.05))
    driving = asyncio.create_task(
        drive(graph, stub_writer(), cancel_event=cancel_event)
    )

    result = await asyncio.wait_for(driving, timeout=2.0)
    await trigger

    assert result.cancelled is True
    assert graph.was_cancelled is True


@pytest.mark.asyncio
async def test_a_stop_closes_the_open_tool_call() -> None:
    cancel_event = asyncio.Event()
    writer = stub_writer()
    trigger = asyncio.create_task(cancel_after(cancel_event, 0.1))

    result = await asyncio.wait_for(
        drive(ToolThenSleepGraph(), writer, cancel_event=cancel_event),
        timeout=2.0,
    )
    await trigger

    assert result.cancelled is True
    closes = [
        c
        for c in writer.chunks
        if c.get("type") == "tool-output-error" and c.get("toolCallId") == "call_open"
    ]
    assert len(closes) == 1
    assert closes[0]["errorText"] == "Stopped by the user."


@pytest.mark.asyncio
async def test_a_raising_graph_writes_the_failure_part_beside_the_error() -> None:
    writer = stub_writer()

    result = await drive(RaisingGraph(), writer)

    assert result.encountered_error is True
    assert [chunk["type"] for chunk in writer.chunks] == [
        "text-delta",
        "error",
        "data-turn-failed",
    ]
    assert writer.chunks[2]["data"] == {"errorText": writer.chunks[1]["errorText"]}


@pytest.mark.asyncio
async def test_a_raising_graph_ends_the_tool_calls_it_left_open() -> None:
    writer = stub_writer()

    await drive(RaisingGraphMidToolCall(), writer)

    assert [chunk["type"] for chunk in writer.chunks] == [
        "tool-input-start",
        "tool-input-available",
        "data-work-lines",
        "tool-input-start",
        "tool-output-available",
        "tool-output-error",
        "data-work-lines",
        "error",
        "data-turn-failed",
    ]
    assert writer.chunks[5]["toolCallId"] == "call-1"
    assert writer.chunks[5]["errorText"] == writer.chunks[7]["errorText"]
    assert [line["status"] for line in writer.chunks[6]["data"]["lines"]] == ["failed"]


def test_the_log_of_a_failed_turn_reduces_to_a_visible_failure() -> None:
    """The chunk log a failed turn leaves rebuilds into three parts."""
    messages = reduce_chunks_to_messages(
        [
            {
                "type": "user-message",
                "message": {"id": "u1", "role": "user", "parts": []},
            },
            {"type": "data-turn-status", "data": {"label": "Queued"}},
            {"type": "start", "messageId": "a1"},
            {"type": "text-start", "id": "t"},
            {
                "type": "text-delta",
                "id": "t",
                "delta": "Looking at PlasmoDB kinases",
            },
            {"type": "text-end", "id": "t"},
            {"type": "error", "errorText": ERROR_TEXT},
            {"type": "data-turn-failed", "data": {"errorText": ERROR_TEXT}},
            {"type": "finish", "finishReason": "error"},
            {"type": "done"},
        ],
    )

    parts = messages[1]["parts"]
    assert [part["type"] for part in parts] == [
        "data-turn-status",
        "text",
        "data-turn-failed",
    ]
    assert parts[2]["data"] == {"errorText": ERROR_TEXT}


async def test_a_pending_title_is_awaited_and_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A title still running when the turn ends is waited for, not cancelled."""

    async def _slow_title() -> str:
        await asyncio.sleep(0.2)
        return "Kinases in gametocytes"

    async def _named(conversation_id: UUID, *, title: str) -> bool:
        del conversation_id, title
        return True

    monkeypatch.setattr(turn_title, "name_conversation_if_unnamed", _named)
    title_task = asyncio.create_task(_slow_title())
    writer = stub_writer()

    await turn_title._write_title(title_task, writer.conversation_id, writer)

    assert title_task.cancelled() is False
    assert [chunk["type"] for chunk in writer.chunks] == ["data-conversation-title"]
    assert writer.chunks[0]["data"]["title"] == "Kinases in gametocytes"


async def _conversation_that_cannot_load(conversation_id: UUID) -> None:
    del conversation_id
    msg = "the conversations table did not answer"
    raise RuntimeError(msg)


@pytest.mark.asyncio
async def test_a_turn_that_fails_before_its_graph_ends_visibly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The setup steps before the graph close the turn the way a graph failure does."""
    monkeypatch.setattr(
        turn_runner, "load_conversation", _conversation_that_cannot_load
    )
    writer = StubWriter(conversation_id=uuid4(), turn_id=uuid4())
    body = ChatRequestBody.model_validate(
        {
            "conversationId": str(writer.conversation_id),
            "messages": [
                {
                    "id": str(uuid4()),
                    "role": "user",
                    "parts": [{"type": "text", "text": "hi"}],
                },
            ],
            "siteId": "plasmodb",
        },
    )

    with pytest.raises(RuntimeError):
        await turn_runner.run_turn(
            request=turn_runner.TurnRequest(body=body, user_id=uuid4()),
            spec=_spec_never_reached(),
            compiled_graph=None,
            memory_store=None,
            writer=writer,
        )

    kinds = [chunk["type"] for chunk in writer.chunks]
    assert kinds == ["error", "data-turn-failed", "finish", "done"]
    assert writer.chunks[0]["errorText"] == turn_failure.STOPPED_BEFORE_IT_RAN
    assert "the conversations table did not answer" not in writer.chunks[0]["errorText"]
    assert writer.chunks[2]["finishReason"] == "error"


def _spec_never_reached() -> Any:
    class _Spec:
        tool_sources: tuple[Any, ...] = ()

    return _Spec()


@pytest.mark.parametrize(
    "failure",
    [RuntimeError("the gene set store is closed"), TimeoutError()],
)
async def test_a_title_the_store_did_not_take_is_logged_and_the_turn_goes_on(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    """Naming the thread never ends a turn before its finish chunk."""

    async def _title() -> str:
        return "Kinases in gametocytes"

    async def _fails(conversation_id: UUID, *, title: str) -> bool:
        del conversation_id, title
        raise failure

    monkeypatch.setattr(turn_title, "name_conversation_if_unnamed", _fails)
    writer = stub_writer()

    await turn_title._write_title(
        asyncio.create_task(_title()), writer.conversation_id, writer
    )

    assert writer.chunks == []


class _WithdrawingGraph:
    def astream(
        self,
        graph_input: dict[str, Any],
        config: dict[str, Any],
        context: Any,
        stream_mode: str,
    ) -> AsyncIterator[Any]:
        del graph_input, config, context, stream_mode
        return self._iter()

    async def _iter(self) -> AsyncIterator[Any]:
        yield {"chunk": {"type": "error", "errorText": "declined"}}
        yield {
            "chunk": {
                "type": "data-turn-withdrawn",
                "data": {"errorText": "declined", "messageId": "u1"},
            },
        }


async def test_a_turn_that_withdrew_its_prompt_names_no_thread_after_it() -> None:
    writer = stub_writer()
    title_task = asyncio.create_task(asyncio.sleep(10, result="Anthrax toxin genes"))

    result = await drive(_WithdrawingGraph(), writer)
    kept = turn_runner.title_of_a_kept_prompt(title_task, result)
    await asyncio.sleep(0)

    assert result.withdrawn is True
    assert result.encountered_error is False
    assert kept is None
    assert title_task.cancelled() is True


async def test_a_turn_that_kept_its_prompt_keeps_its_title() -> None:
    title_task = asyncio.create_task(asyncio.sleep(0, result="Kinases"))

    kept = turn_runner.title_of_a_kept_prompt(title_task, DriveResult())

    assert kept is title_task
    assert await title_task == "Kinases"


@pytest.mark.asyncio
async def test_cancel_title_task_cancels_and_drains_an_inflight_task() -> None:
    released = asyncio.Event()

    async def _hang() -> str:
        try:
            await asyncio.sleep(30)
            return "never"
        finally:
            released.set()

    task = asyncio.create_task(_hang())
    await asyncio.sleep(0)
    await turn_title.cancel_title_task(task)

    assert task.cancelled() is True
    assert released.is_set() is True


@pytest.mark.asyncio
async def test_a_stop_closes_the_reply_it_cut_short() -> None:
    cancel_event = asyncio.Event()
    writer = stub_writer()
    trigger = asyncio.create_task(cancel_after(cancel_event, 0.1))

    await asyncio.wait_for(
        drive(HalfReplyGraph(fails=False), writer, cancel_event=cancel_event),
        timeout=2.0,
    )
    await trigger

    assert [c for c in writer.chunks if c["type"] == "text-end"] == [
        {"type": "text-end", "id": "reply"}
    ]


@pytest.mark.asyncio
async def test_a_failure_closes_the_reply_it_cut_short() -> None:
    writer = stub_writer()

    await drive(HalfReplyGraph(fails=True), writer)

    assert [chunk["type"] for chunk in writer.chunks] == [
        "text-start",
        "text-delta",
        "text-end",
        "error",
        "data-turn-failed",
    ]
