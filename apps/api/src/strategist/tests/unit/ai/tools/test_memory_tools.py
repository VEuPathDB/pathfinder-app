"""What ``remember``, ``recall``, and ``forget_stored_memory`` do with the store."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from assistant_core.memory.schemas import MemoryValue
from assistant_core.memory.store import memory_namespace
from pydantic_ai import ModelRetry, RunContext

from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone.memory_tools import (
    forget_stored_memory,
    recall,
    remember,
)
from strategist.domain.memory import MemoryKind
from strategist.tests._support.recording_memory_store import RecordingMemoryStore
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import agent_run_context


async def _remember(ctx: RunContext[AgentDeps], kind: MemoryKind, content: str) -> str:
    return returned(
        await remember(
            ctx,
            kind=kind,
            name="Default organism",
            summary="the organism a turn assumes",
            content={"organism": content},
        ),
        str,
    )


def _one_user(
    store: RecordingMemoryStore, site_id: str = "plasmodb"
) -> RunContext[AgentDeps]:
    ctx = agent_run_context(site_id=site_id)
    ctx.deps.memory_store = store
    return ctx


async def test_a_second_preference_of_one_name_replaces_the_first() -> None:
    store = RecordingMemoryStore()
    ctx = _one_user(store)

    first = await _remember(ctx, "preference", "P. falciparum 3D7")
    second = await _remember(ctx, "preference", "Plasmodium berghei ANKA")

    assert len(store.rows) == 1
    (payload,) = store.rows.values()
    assert payload["content"] == {"organism": "Plasmodium berghei ANKA"}
    assert first.startswith("Saved")
    assert second.startswith("Updated")


async def test_two_cases_of_one_name_are_both_kept() -> None:
    store = RecordingMemoryStore()
    ctx = _one_user(store)

    await _remember(ctx, "case", "P. falciparum 3D7")
    await _remember(ctx, "case", "Plasmodium berghei ANKA")

    assert len(store.rows) == 2


async def test_a_preference_with_no_name_is_sent_back_to_the_model() -> None:
    """A key derived from nothing would be one bucket for every such name."""
    ctx = _one_user(RecordingMemoryStore())

    with pytest.raises(ModelRetry, match="name"):
        await remember(
            ctx,
            kind="preference",
            name="???",
            summary="the organism a turn assumes",
            content={"organism": "Plasmodium berghei ANKA"},
        )


async def test_recall_scopes_by_site_auto_retrieve_and_conversation() -> None:
    store = RecordingMemoryStore()
    ctx = _one_user(store, site_id="plasmodb")
    assert ctx.deps.user_id is not None
    current_conv = uuid4()
    other_conv = uuid4()
    entries = [
        ("keep", "plasmodb", True, other_conv),
        ("global", None, True, other_conv),
        ("other-site", "toxodb", True, other_conv),
        ("paused", "plasmodb", False, other_conv),
        ("self-conv", "plasmodb", True, current_conv),
    ]
    for name, site, auto, source in entries:
        await store.aput(
            memory_namespace(user_id=ctx.deps.user_id, kind="case"),
            name,
            MemoryValue(
                kind="case",
                name=name,
                summary=name,
                site_id=site,
                auto_retrieve=auto,
                source_conversation_id=source,
                content={"name": name},
                created_at=datetime.now(UTC),
            ).model_dump(mode="json"),
        )

    found = await recall(
        ctx, "query", kind="case", top_k=5, exclude_conversation_id=current_conv
    )

    assert {hit.key for hit in found} == {"keep", "global"}


async def test_recall_does_not_starve_one_kind_when_kind_is_omitted() -> None:
    store = RecordingMemoryStore()
    ctx = _one_user(store, site_id="plasmodb")
    assert ctx.deps.user_id is not None
    for idx in range(4):
        await store.aput(
            memory_namespace(user_id=ctx.deps.user_id, kind="case"),
            f"case-{idx}",
            MemoryValue(
                kind="case",
                name=f"Case {idx}",
                summary=f"Malaria candidate {idx}",
                site_id="plasmodb",
                content={},
                created_at=datetime.now(UTC),
            ).model_dump(mode="json"),
        )

    found = await recall(ctx, "malaria", kind=None, top_k=4)

    assert len(found) == 4


async def test_forget_stored_memory_deletes_match_and_flags_ambiguity() -> None:
    store = RecordingMemoryStore()
    ctx = _one_user(store)
    await _remember(ctx, "preference", "P. falciparum 3D7")
    await _remember(ctx, "knowledge", "P. falciparum 3D7")

    ambiguous = await forget_stored_memory(ctx, "Default organism")
    assert ambiguous is not None
    assert ambiguous.deleted is None
    assert ambiguous.status == "warn"
    assert len(store.rows) == 2

    removed = await forget_stored_memory(ctx, "Default organism", kind="preference")
    assert removed is not None
    assert removed.deleted is not None
    assert removed.kind == "preference"
    assert len(store.rows) == 1
