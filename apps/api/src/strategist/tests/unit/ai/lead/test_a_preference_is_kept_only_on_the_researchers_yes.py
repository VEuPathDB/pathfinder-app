"""Non-blocking remember, forget_memory, and search_memory at the Lead."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from typing import Any

import pytest
from assistant_core.memory.store import memory_namespace

from strategist.ai.lead import lead_memory_tools
from strategist.ai.lead.lead_memory_tools import (
    forget_memory,
    remember,
    search_memory,
)
from strategist.domain.memory import MemoryKind
from strategist.tests._support.explore_turns import chunks_of
from strategist.tests._support.recording_memory_store import RecordingMemoryStore
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


def _saved_events(written: list[object]) -> list[dict[str, Any]]:
    return [
        chunk["data"]
        for chunk in chunks_of(written)
        if chunk.get("type") == "data-memory-saved"
        and isinstance(chunk.get("data"), dict)
    ]


async def _remember(
    monkeypatch: pytest.MonkeyPatch,
    store: RecordingMemoryStore | None,
    kind: MemoryKind,
    *,
    written: list[object],
) -> tuple[str, list[str]]:
    ctx = lead_run_context(tool_call_id="call_remember")
    ctx.deps.runtime = dataclasses.replace(ctx.deps.runtime, memory_store=store)
    monkeypatch.setattr(lead_memory_tools, "get_stream_writer", lambda: written.append)
    out = await remember(
        ctx,
        kind=kind,
        name="Default organism",
        summary="Always use Plasmodium falciparum 3D7",
        content={"organism": "Plasmodium falciparum 3D7"},
    )
    return returned(out, str), list(ctx.deps.state.domain.shown_memories)


@pytest.mark.parametrize(
    "kind", ["preference", "knowledge", "gene_set_note", "strategy", "case"]
)
async def test_remember_saves_immediately_without_blocking_and_emits_saved_event(
    monkeypatch: pytest.MonkeyPatch,
    kind: MemoryKind,
) -> None:
    store = RecordingMemoryStore()
    written: list[object] = []

    text, shown = await _remember(monkeypatch, store, kind, written=written)

    assert len(store.rows) == 1
    assert "Default organism" in text
    assert any(isinstance(k, str) and k.startswith(f"{kind}:") for k in shown)
    saved = _saved_events(written)
    assert len(saved) == 1
    assert saved[0]["action"] == "saved"
    assert saved[0]["kind"] == kind


async def test_remember_when_memory_is_off_returns_notice_without_blocking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written: list[object] = []

    text, _shown = await _remember(monkeypatch, None, "preference", written=written)

    assert "turned off" in text
    assert written == []


async def test_forget_memory_removes_entry_and_emits_forgotten_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = RecordingMemoryStore()
    ctx = lead_run_context(tool_call_id="call_forget")
    ctx.deps.runtime = dataclasses.replace(ctx.deps.runtime, memory_store=store)
    written: list[object] = []
    monkeypatch.setattr(lead_memory_tools, "get_stream_writer", lambda: written.append)

    await remember(
        ctx,
        kind="preference",
        name="Default organism",
        summary="Always use Plasmodium falciparum 3D7",
        content={"organism": "Plasmodium falciparum 3D7"},
    )
    assert len(store.rows) == 1

    out = await forget_memory(ctx, "Default organism", kind="preference")

    assert "Removed Default organism" in returned(out, str)
    assert store.rows == {}
    events = _saved_events(written)
    assert [e["action"] for e in events] == ["saved", "forgotten"]


async def test_search_memory_excludes_current_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = RecordingMemoryStore()
    ctx = lead_run_context(tool_call_id="call_search")
    assert ctx.deps.user_id is not None
    ctx.deps.runtime = dataclasses.replace(ctx.deps.runtime, memory_store=store)
    monkeypatch.setattr(lead_memory_tools, "get_stream_writer", lambda: lambda _c: None)

    for label, source in (
        ("same-thread", ctx.deps.state.conversation_id),
        ("other-thread", None),
    ):
        await store.aput(
            memory_namespace(user_id=ctx.deps.user_id, kind="knowledge"),
            label,
            {
                "kind": "knowledge",
                "name": label,
                "summary": f"Plasmodium {label}",
                "tags": [],
                "siteId": "plasmodb",
                "content": {},
                "autoRetrieve": True,
                "sourceConversationId": None if source is None else str(source),
                "createdAt": datetime.now(UTC).isoformat(),
            },
        )

    out = await search_memory(ctx, "Plasmodium", kind="knowledge")

    hits = returned(out, list)
    assert [hit["name"] for hit in hits] == ["other-thread"]
