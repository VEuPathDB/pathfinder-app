from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from veupathdb.wdk import SearchRequest
from veupathdb_mcp.search_line import search_line_gate

from strategist.ai.conversation import turn_runner
from strategist.domain.work_lines import WorkLines
from strategist.platform.running_call import running_call
from strategist.tests.unit.ai.conversation._turn_drive import drive, stub_writer


class _SlowLine:
    @asynccontextmanager
    async def hold(self, site_id: str) -> AsyncIterator[None]:
        del site_id
        await asyncio.sleep(0.05)
        yield


def _called(call_id: str) -> dict[str, Any]:
    return {
        "chunk": {
            "type": "tool-input-available",
            "toolCallId": call_id,
            "toolName": "count_search",
            "input": {"searchName": call_id},
        }
    }


class _TwoCallsOneWaits:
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
        yield _called("call_a")
        yield _called("call_b")
        gate = search_line_gate(_SlowLine(), lambda _: True, notice_seconds=0.0)
        request = SearchRequest(site_id="plasmodb", kind="report")
        with running_call("call_a"):
            async with gate(request):
                pass


async def test_a_search_that_waits_marks_only_its_own_calls_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _no_poll(**_: Any) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(turn_runner, "watch_for_cancel", _no_poll)
    writer = stub_writer()

    await drive(_TwoCallsOneWaits(), writer)

    waits = [
        [
            (line.call_ids, line.waiting)
            for line in WorkLines.model_validate(c["data"]).lines
        ]
        for c in writer.chunks
        if c["type"] == "data-work-lines"
    ]
    assert (
        waits[-2:],
        [c for c in writer.chunks if c["type"] == "data-turn-status"],
    ) == (
        [
            [(["call_a"], "Waiting for PlasmoDB"), (["call_b"], None)],
            [(["call_a"], None), (["call_b"], None)],
        ],
        [],
    )
