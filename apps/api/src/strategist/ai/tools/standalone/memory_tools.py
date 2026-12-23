"""LLM-callable memory tools: search_memory, remember, and forget_memory."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.memory.deadline import memory_store_deadline
from assistant_core.memory.retrieval import rerank_by_hybrid_score
from assistant_core.memory.schemas import MemoryValue
from assistant_core.memory.store import MemoryStore, StoredMemory
from pydantic_ai import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import RunContext

from strategist.ai.graph.runtime import AgentDeps
from strategist.domain.memory import (
    MEMORY_KINDS,
    STANDING_MEMORY_KINDS,
    MemoryKind,
    UnnamedMemoryError,
    standing_memory_key,
)

KIND_LABELS: dict[MemoryKind, str] = {
    "gene_set_note": "Gene set",
    "strategy": "Strategy",
    "preference": "Preference",
    "knowledge": "Knowledge",
    "case": "Case",
}

_FORGET_SCAN_LIMIT = 200


@dataclass(frozen=True)
class StoredWrite:
    """Outcome of writing one memory via ``remember``."""

    key: str
    kind: MemoryKind
    name: str
    summary: str
    replaced: bool
    site_id: str | None


@dataclass(frozen=True)
class ForgetOutcome:
    """Outcome of attempting to forget one memory."""

    deleted: StoredMemory | None
    kind: MemoryKind | None
    message: str
    result: str
    status: ToolSummaryStatus


def _standing_key(kind: MemoryKind, name: str) -> str | None:
    """The key a kind of this name is written under, or None for a new row."""
    if kind not in STANDING_MEMORY_KINDS:
        return None
    try:
        return standing_memory_key(name)
    except UnnamedMemoryError as unnamed:
        msg = (
            f"{unnamed} Call remember again with a short name for what this "
            f"states, such as 'Default organism'."
        )
        raise ModelRetry(msg) from unnamed


def _admits_recall(
    stored: StoredMemory,
    *,
    site_id: str | None,
    exclude_conversation_id: UUID | None,
) -> bool:
    value = stored.value
    if not value.auto_retrieve:
        return False
    if site_id is not None and value.site_id not in (None, site_id):
        return False
    return (
        exclude_conversation_id is None
        or value.source_conversation_id != exclude_conversation_id
    )


async def recall(
    ctx: RunContext[AgentDeps],
    query: str,
    kind: MemoryKind | None = None,
    top_k: int = 5,
    *,
    exclude_conversation_id: UUID | None = None,
) -> list[StoredMemory]:
    """The user's memories nearest ``query``, ``top_k`` of them across the kinds
    or of one kind, scoped to this site and reranked globally by hybrid score."""
    store_raw = ctx.deps.memory_store
    user_id = ctx.deps.user_id
    if store_raw is None or user_id is None:
        return []
    mem_store = MemoryStore(store=store_raw)
    kinds: tuple[str, ...] = (kind,) if kind is not None else MEMORY_KINDS
    per_kind = max(1, top_k)
    async with memory_store_deadline("memory search"):
        batches = await asyncio.gather(
            *(
                mem_store.semantic_search(
                    user_id=user_id,
                    kind=k,
                    query=query,
                    top_k=per_kind,
                )
                for k in kinds
            )
        )
    candidates = [
        hit
        for hits in batches
        for hit in hits
        if _admits_recall(
            hit,
            site_id=ctx.deps.site_id,
            exclude_conversation_id=exclude_conversation_id,
        )
    ]
    return rerank_by_hybrid_score(candidates)[:top_k]


def recalled_return(
    ctx: RunContext[Any], recalled: list[StoredMemory]
) -> ToolReturn[list[dict[str, object]]]:
    """The recalled memories as the model reads them."""
    found = [stored.value.model_dump(mode="json") for stored in recalled]
    return with_summary(
        found,
        action="Searched memories",
        result=count_noun(len(found), "memory") if found else "No matching memories",
        ctx=ctx,
        status="ok",
    )


async def search_memory(
    ctx: RunContext[AgentDeps],
    query: str,
    kind: MemoryKind | None = None,
    top_k: int = 5,
) -> ToolReturn[list[dict[str, object]]]:
    """Search the user's cross-thread memory semantically.

    Retrieves up to ``top_k`` hits per kind (or all from ``kind`` when given),
    scopes them to the active site, and reranks globally by hybrid score.
    """
    return recalled_return(ctx, await recall(ctx, query, kind, top_k))


async def store_memory(
    ctx: RunContext[AgentDeps],
    kind: MemoryKind,
    name: str,
    summary: str,
    content: dict[str, object],
    tags: list[str] | None = None,
    *,
    source_conversation_id: UUID | None = None,
) -> StoredWrite | None:
    """Persist one memory and return its stored key and replacement flag."""
    store_raw = ctx.deps.memory_store
    user_id = ctx.deps.user_id
    if store_raw is None or user_id is None:
        return None
    mem_store = MemoryStore(store=store_raw)
    value = MemoryValue(
        kind=kind,
        name=name,
        summary=summary,
        tags=tags or [],
        site_id=ctx.deps.site_id,
        content=content,
        source_conversation_id=source_conversation_id,
        created_at=datetime.now(UTC),
    )
    key = _standing_key(kind, name)
    async with memory_store_deadline("memory write"):
        replaced = key is not None and (
            await mem_store.get(user_id=user_id, kind=kind, key=key) is not None
        )
        stored_key = await mem_store.put(user_id=user_id, value=value, key=key)
    return StoredWrite(
        key=stored_key,
        kind=kind,
        name=name,
        summary=summary,
        replaced=replaced,
        site_id=ctx.deps.site_id,
    )


async def remember(
    ctx: RunContext[AgentDeps],
    kind: MemoryKind,
    name: str,
    summary: str,
    content: dict[str, object],
    tags: list[str] | None = None,
) -> ToolReturn[str]:
    """Store an explicit memory for this user.

    Args:
        kind: Which memory kind the entry belongs to. ``preference`` holds
            standing preferences (default organism, preferred datasets);
            ``knowledge`` holds domain facts or project context.
        name: Short, recall-friendly title, such as "Default organism".
            Reuse the exact existing name to update an earlier preference.
        summary: One-line summary shown in retrieval and settings previews.
        content: Durable structured payload (counts, IDs, criteria) a later
            conversation can act on directly.
        tags: Retrieval tags, such as an organism, a technique, or a dataset.
            The site ID is recorded automatically on ``site_id``.
    """
    written = await store_memory(
        ctx,
        kind=kind,
        name=name,
        summary=summary,
        content=content,
        tags=tags,
    )
    if written is None:
        return with_summary(
            "Cross-thread memory is turned off on this account.",
            action="Saved to memory",
            result="Memory is turned off",
            ctx=ctx,
            status="warn",
        )
    verb = "Updated" if written.replaced else "Saved"
    action = "Updated memory" if written.replaced else "Saved to memory"
    return with_summary(
        f"{verb} {written.name} as {KIND_LABELS[written.kind]} under {written.key}",
        action=action,
        result=f"{KIND_LABELS[written.kind]}: {written.name}",
        ctx=ctx,
    )


def _matches_target(stored: StoredMemory, target: str, slug: str | None) -> bool:
    if stored.key == target:
        return True
    if slug is not None and stored.key == slug:
        return True
    return stored.value.name.strip().casefold() == target.casefold()


async def _scan_matches(
    mem_store: MemoryStore,
    *,
    user_id: UUID,
    site_id: str | None,
    kinds: tuple[MemoryKind, ...],
    target: str,
) -> list[tuple[MemoryKind, StoredMemory]]:
    slug: str | None = (
        standing_memory_key(target)
        if any(c.isascii() and c.isalnum() for c in target)
        else None
    )
    listings = await asyncio.gather(
        *(
            mem_store.list_all(
                user_id=user_id,
                kind=k,
                limit=_FORGET_SCAN_LIMIT,
            )
            for k in kinds
        )
    )
    return [
        (k, item)
        for k, items in zip(kinds, listings, strict=True)
        for item in items
        if (site_id is None or item.value.site_id in (None, site_id))
        and _matches_target(item, target, slug)
    ]


async def forget_stored_memory(
    ctx: RunContext[AgentDeps],
    name_or_key: str,
    kind: MemoryKind | None = None,
) -> ForgetOutcome | None:
    """Find and delete one memory matching ``name_or_key``."""
    store_raw = ctx.deps.memory_store
    user_id = ctx.deps.user_id
    if store_raw is None or user_id is None:
        return None
    target = name_or_key.strip()
    if not target:
        msg = "Pass the exact memory name or key to forget."
        raise ModelRetry(msg)
    mem_store = MemoryStore(store=store_raw)
    kinds: tuple[MemoryKind, ...] = (kind,) if kind is not None else MEMORY_KINDS
    async with memory_store_deadline("memory delete"):
        matches = await _scan_matches(
            mem_store,
            user_id=user_id,
            site_id=ctx.deps.site_id,
            kinds=kinds,
            target=target,
        )
        if not matches:
            return ForgetOutcome(
                deleted=None,
                kind=None,
                message=f"No saved memory matched {target!r}.",
                result="No match found",
                status="empty",
            )
        if len(matches) > 1:
            described = ", ".join(
                f"{item.value.name!r} ({k}, key={item.key})" for k, item in matches[:5]
            )
            return ForgetOutcome(
                deleted=None,
                kind=None,
                message=(
                    f"Multiple memories matched {target!r}: {described}. "
                    "Call forget_memory again with the exact kind or key."
                ),
                result="Multiple matches",
                status="warn",
            )
        matched_kind, matched = matches[0]
        await mem_store.delete(user_id=user_id, kind=matched_kind, key=matched.key)
    return ForgetOutcome(
        deleted=matched,
        kind=matched_kind,
        message=(
            f"Removed {matched.value.name} ({KIND_LABELS[matched_kind]}) from memory."
        ),
        result=f"{KIND_LABELS[matched_kind]}: {matched.value.name}",
        status="ok",
    )
