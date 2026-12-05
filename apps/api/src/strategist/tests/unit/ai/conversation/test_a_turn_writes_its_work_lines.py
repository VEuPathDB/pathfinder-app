from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from strategist.domain.work_lines import WORK_LINES_PART, WorkLines
from strategist.tests.unit.ai.conversation._turn_drive import drive, stub_writer


@dataclass
class _Graph:
    chunks: list[dict[str, Any]]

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
        for chunk in self.chunks:
            yield {"chunk": chunk}


_AUDIT_TURN: list[dict[str, Any]] = [
    {
        "type": "tool-input-available",
        "toolCallId": "c1",
        "toolName": "read_gene_record",
        "input": {"geneId": "PF3D7_0100100"},
    },
    {"type": "tool-output-available", "toolCallId": "c1", "output": "read"},
    {
        "type": "data-tool-summary",
        "data": {
            "toolCallId": "c1",
            "action": "Read the gene record of PF3D7_0100100",
            "result": "Erythrocyte membrane protein 1",
            "status": "ok",
        },
    },
]


async def test_a_turn_of_any_assistant_writes_its_lines_after_each_call() -> None:
    writer = stub_writer()

    await drive(_Graph(_AUDIT_TURN), writer)

    kinds = [chunk["type"] for chunk in writer.chunks]
    last = [c for c in writer.chunks if c["type"] == WORK_LINES_PART][-1]
    assert kinds == [
        "tool-input-available",
        WORK_LINES_PART,
        "tool-output-available",
        WORK_LINES_PART,
        "data-tool-summary",
        WORK_LINES_PART,
    ]
    assert [
        (line.action, line.result, line.status)
        for line in WorkLines.model_validate(last["data"]).lines
    ] == [
        (
            "Read the gene record of PF3D7_0100100",
            "Erythrocyte membrane protein 1",
            "ok",
        )
    ]
