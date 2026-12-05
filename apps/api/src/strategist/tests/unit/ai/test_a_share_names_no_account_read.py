from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import (
    BaseChunk,
    ToolInputAvailableChunk,
    ToolOutputAvailableChunk,
)

from strategist.ai.conversation.work_log import WorkLog
from strategist.ai.explore import account_reads
from strategist.ai.explore.account_reads import read_gene_set
from strategist.ai.tools.standalone.memory_tools import recalled_return
from strategist.domain.owner_reads import without_owner_reads
from strategist.services.gene_sets.types import GeneSet
from strategist.tests._support.run_context import lead_run_context

_QUERY = "my unpublished knockout screen"
_SET_NAME = "Lab bench candidates"
_REASON = "to read Lab bench candidates"


def _wire(chunk: BaseChunk) -> dict[str, Any]:
    return chunk.model_dump(by_alias=True, mode="json", exclude_none=True)


def _streamed(
    log: WorkLog, call_id: str, tool: str, args: dict[str, Any], answer: ToolReturn
) -> list[dict[str, Any]]:
    sent = [
        _wire(
            ToolInputAvailableChunk(tool_call_id=call_id, tool_name=tool, input=args)
        ),
        *(_wire(part) for part in answer.metadata or []),
        _wire(ToolOutputAvailableChunk(tool_call_id=call_id, output="read")),
    ]
    return [written for chunk in sent for written in [chunk, *log.saw(chunk)]]


async def test_a_share_names_no_memory_query_and_no_gene_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context()
    held = GeneSet(
        id="gs1",
        name=_SET_NAME,
        site_id="plasmodb",
        gene_ids=["PF3D7_0102200"],
        source="strategy",
        user_id=ctx.deps.state.user_id,
    )

    async def _get(gene_set_id: str, *, user_id: UUID | None) -> GeneSet | None:
        del gene_set_id, user_id
        return held

    async def _allowed(conversation_id: UUID, user_id: UUID) -> bool:
        del conversation_id, user_id
        return True

    monkeypatch.setattr(account_reads, "standing_leave", _allowed)
    monkeypatch.setattr(account_reads, "get_gene_set", _get)
    log = WorkLog()
    chunks = [
        *_streamed(
            log,
            "c1",
            "search_memory",
            {"query": _QUERY, "reason": "to recall the earlier screen"},
            recalled_return(ctx, []),
        ),
        *_streamed(
            log,
            "c2",
            "read_gene_set",
            {"geneSetId": "gs1", "reason": _REASON},
            await read_gene_set(ctx, gene_set_id="gs1"),
        ),
    ]

    shared = json.dumps(without_owner_reads(chunks))

    assert [secret for secret in (_QUERY, _SET_NAME) if secret in shared] == []
    assert ("data-work-lines" in shared, "Read a gene set" in shared) == (True, True)
