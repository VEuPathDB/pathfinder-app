"""The fake graphs and the writer that drive ``_drive_graph`` in its tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from strategist.ai.conversation import turn_runner
from strategist.ai.conversation._turn_helpers import DriveResult
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.tests._support.stopped_graphs import KeepsNoStoppedRun

ERROR_TEXT = (
    "The worker running this turn stopped before it finished. "
    "Send the message again to retry."
)


@dataclass
class StubWriter:
    conversation_id: UUID
    turn_id: UUID
    chunks: list[dict[str, Any]] = field(default_factory=list)

    async def write(self, chunk: dict[str, Any]) -> int:
        self.chunks.append(chunk)
        return len(self.chunks)


@dataclass
class RuntimeCtx:
    cancel_event: asyncio.Event


class SlowGraph(KeepsNoStoppedRun):
    """Yields one custom chunk after a long sleep, long enough to cancel mid-flight."""

    def __init__(self, sleep_for: float = 5.0) -> None:
        self.sleep_for = sleep_for
        self.was_cancelled = False

    def astream(
        self,
        graph_input: dict[str, Any],
        config: dict[str, Any],
        context: Any,
        stream_mode: list[str],
    ) -> AsyncIterator[tuple[str, Any]]:
        del graph_input, config, context, stream_mode
        return self._iter()

    async def _iter(self) -> AsyncIterator[tuple[str, Any]]:
        try:
            await asyncio.sleep(self.sleep_for)
        except asyncio.CancelledError:
            self.was_cancelled = True
            raise
        yield ("custom", {"type": "data-noop"})


class ToolThenSleepGraph(KeepsNoStoppedRun):
    """Emits one open tool call, then sleeps long enough to be stopped."""

    def __init__(self) -> None:
        self.was_cancelled = False

    def astream(
        self,
        graph_input: dict[str, Any],
        config: dict[str, Any],
        context: Any,
        stream_mode: str,
    ) -> AsyncIterator[dict[str, Any]]:
        del graph_input, config, context, stream_mode
        return self._iter()

    async def _iter(self) -> AsyncIterator[dict[str, Any]]:
        yield {
            "chunk": {
                "type": "tool-input-available",
                "toolCallId": "call_open",
                "toolName": "think",
                "input": {},
            },
        }
        try:
            await asyncio.sleep(10.0)
        except asyncio.CancelledError:
            self.was_cancelled = True
            raise


class RaisingGraph:
    """Fails the way a driver fails: partway through the stream."""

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
        yield {"chunk": {"type": "text-delta", "id": "t", "delta": "Look"}}
        raise RuntimeError(ERROR_TEXT)


class HalfReplyGraph(KeepsNoStoppedRun):
    """Writes the start of a reply, then sleeps or fails before the reply ends."""

    def __init__(self, *, fails: bool) -> None:
        self.fails = fails

    def astream(
        self,
        graph_input: dict[str, Any],
        config: dict[str, Any],
        context: Any,
        stream_mode: str,
    ) -> AsyncIterator[dict[str, Any]]:
        del graph_input, config, context, stream_mode
        return self._iter()

    async def _iter(self) -> AsyncIterator[dict[str, Any]]:
        yield {"chunk": {"type": "text-start", "id": "reply"}}
        yield {"chunk": {"type": "text-delta", "id": "reply", "delta": "Kinases on"}}
        if self.fails:
            raise RuntimeError(ERROR_TEXT)
        await asyncio.sleep(10.0)


class RaisingGraphMidToolCall:
    """Fails while a tool call is open, the way a killed tool call leaves it."""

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
        yield {
            "chunk": {
                "type": "tool-input-start",
                "toolCallId": "call-1",
                "toolName": "search_studies",
            },
        }
        yield {
            "chunk": {
                "type": "tool-input-available",
                "toolCallId": "call-1",
                "toolName": "search_studies",
                "input": {"limit": 5},
            },
        }
        yield {
            "chunk": {
                "type": "tool-input-start",
                "toolCallId": "call-2",
                "toolName": "list_sites",
            },
        }
        yield {"chunk": {"type": "tool-output-available", "toolCallId": "call-2"}}
        raise RuntimeError(ERROR_TEXT)


def body(conversation_id: UUID) -> ChatRequestBody:
    return ChatRequestBody.model_validate(
        {
            "id": str(conversation_id),
            "trigger": "submit-message",
            "messages": [
                {
                    "id": str(uuid4()),
                    "role": "user",
                    "parts": [{"type": "text", "text": "hi"}],
                },
            ],
            "conversationId": str(conversation_id),
            "siteId": "plasmodb",
        },
    )


async def drive(
    graph: Any,
    writer: StubWriter,
    *,
    cancel_event: asyncio.Event | None = None,
) -> DriveResult:
    return await turn_runner._drive_graph(
        body=body(writer.conversation_id),
        graph_input={"turn_message_id": writer.turn_id, "user_id": uuid4()},
        compiled_graph=graph,
        runtime_context=RuntimeCtx(cancel_event=cancel_event or asyncio.Event()),
        writer=writer,
    )


def stub_writer() -> StubWriter:
    return StubWriter(conversation_id=uuid4(), turn_id=uuid4())


async def cancel_after(cancel_event: asyncio.Event, delay: float) -> None:
    await asyncio.sleep(delay)
    cancel_event.set()
