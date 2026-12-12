from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Annotated

from assistant_core.memory.deadline import (
    MemoryStoreTimeoutError,
    memory_store_deadline,
)
from assistant_core.memory.retrieval import rerank_by_hybrid_score
from assistant_core.memory.schemas import MemoryValue
from assistant_core.memory.store import MemoryStore, StoredMemory
from assistant_core.platform.db import async_session_factory
from fastapi import APIRouter, HTTPException, Query, Response, status

from strategist.ai.capabilities.metering import spend_charged_to
from strategist.domain.memory import (
    MEMORY_KINDS,
    STANDING_MEMORY_KINDS,
    MemoryKind,
    UnnamedMemoryError,
    standing_memory_key,
)
from strategist.transport.http.deps import CurrentUser, MemoryStoreDep
from strategist.transport.http.schemas.memories import (
    MemoryCreateRequest,
    MemoryEditRequest,
    MemoryItem,
    MemoryListResponse,
    MemorySearchResponse,
)

router = APIRouter(prefix="/api/v1/memories", tags=["memories"])

_MAX_PAGE_LIMIT: int = 200
_DEFAULT_PAGE_LIMIT: int = 50
_SEARCH_PER_KIND: int = 10
_SEARCH_RETURN_LIMIT: int = 15


def _to_item(stored: StoredMemory) -> MemoryItem:
    return MemoryItem.model_validate(
        {"key": stored.key, "value": stored.value.model_dump(mode="python")}
    )


def _admits_site(stored: StoredMemory, site_id: str | None) -> bool:
    return site_id is None or stored.value.site_id in (None, site_id)


def _clean_text(value: str, field_name: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} must not be blank",
        )
    return stripped


def _standing_key_or_422(kind: MemoryKind, name: str) -> str | None:
    if kind not in STANDING_MEMORY_KINDS:
        return None
    try:
        return standing_memory_key(name)
    except UnnamedMemoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _bounded[T](operation: str, work: Awaitable[T]) -> T:
    try:
        async with memory_store_deadline(operation):
            return await work
    except MemoryStoreTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="memory store timed out",
        ) from exc


async def _list_kind_page(
    store: MemoryStore,
    *,
    user_id: CurrentUser,
    kind: MemoryKind,
    limit: int,
    offset: int,
) -> tuple[MemoryKind, list[StoredMemory]]:
    rows = await store.list_all(
        user_id=user_id,
        kind=kind,
        limit=limit,
        offset=offset,
    )
    return kind, rows


@router.get("", response_model=MemoryListResponse)
async def list_memories(
    store: MemoryStoreDep,
    user_id: CurrentUser,
    limit: Annotated[
        int,
        Query(ge=1, le=_MAX_PAGE_LIMIT, description="Per-namespace page size"),
    ] = _DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0, description="Per-namespace offset")] = 0,
    kind: Annotated[MemoryKind | None, Query()] = None,
    site_id: Annotated[str | None, Query(alias="siteId")] = None,
) -> MemoryListResponse:
    target_kinds: tuple[MemoryKind, ...] = (kind,) if kind is not None else MEMORY_KINDS
    pages = await _bounded(
        "memory list",
        asyncio.gather(
            *(
                _list_kind_page(
                    store, user_id=user_id, kind=k, limit=limit, offset=offset
                )
                for k in target_kinds
            )
        ),
    )
    buckets: dict[MemoryKind, list[MemoryItem]] = {k: [] for k in MEMORY_KINDS}
    has_more_by_kind: dict[MemoryKind, bool] = {}
    for k, stored in pages:
        buckets[k] = [_to_item(s) for s in stored if _admits_site(s, site_id)]
        has_more_by_kind[k] = len(stored) >= limit
    return MemoryListResponse(
        gene_set_notes=buckets["gene_set_note"],
        strategies=buckets["strategy"],
        preferences=buckets["preference"],
        knowledge=buckets["knowledge"],
        cases=buckets["case"],
        page_size=limit,
        offset=offset,
        has_more=any(has_more_by_kind.values()),
        has_more_by_kind=has_more_by_kind,
    )


@router.post("", response_model=MemoryItem, status_code=status.HTTP_201_CREATED)
async def create_memory(
    body: MemoryCreateRequest,
    store: MemoryStoreDep,
    user_id: CurrentUser,
) -> MemoryItem:
    name = _clean_text(body.name, "name")
    summary = _clean_text(body.summary, "summary")
    key = _standing_key_or_422(body.kind, name)
    site_id = body.site_id.strip() if body.site_id is not None else None
    value = MemoryValue(
        kind=body.kind,
        name=name,
        summary=summary,
        tags=[tag.strip() for tag in body.tags if tag.strip()],
        site_id=site_id or None,
        content=body.content,
        auto_retrieve=body.auto_retrieve,
        created_at=datetime.now(UTC),
    )
    async with spend_charged_to(async_session_factory, user_id=user_id):
        stored_key = await _bounded(
            "memory create",
            store.put(user_id=user_id, value=value, key=key),
        )
    return MemoryItem.model_validate(
        {"key": stored_key, "value": value.model_dump(mode="python")}
    )


@router.get("/search", response_model=MemorySearchResponse)
async def search_memories(
    store: MemoryStoreDep,
    user_id: CurrentUser,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    site_id: Annotated[str | None, Query(alias="siteId")] = None,
) -> MemorySearchResponse:
    query = _clean_text(q, "q")
    async with spend_charged_to(async_session_factory, user_id=user_id):
        batches = await _bounded(
            "memory search",
            asyncio.gather(
                *(
                    store.semantic_search(
                        user_id=user_id,
                        kind=k,
                        query=query,
                        top_k=_SEARCH_PER_KIND,
                    )
                    for k in MEMORY_KINDS
                )
            ),
        )
    filtered = [hit for hits in batches for hit in hits if _admits_site(hit, site_id)]
    ranked = rerank_by_hybrid_score(filtered)[:_SEARCH_RETURN_LIMIT]
    return MemorySearchResponse(hits=[_to_item(hit) for hit in ranked])


@router.patch("/{key}", response_model=MemoryItem)
async def edit_memory(
    key: str,
    kind: Annotated[MemoryKind, Query()],
    body: MemoryEditRequest,
    store: MemoryStoreDep,
    user_id: CurrentUser,
) -> MemoryItem:
    current = await _bounded(
        "memory lookup",
        store.get(user_id=user_id, kind=kind, key=key),
    )
    if current is None:
        raise HTTPException(status_code=404, detail="memory not found")
    updates = {
        k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None
    }
    if "name" in updates and isinstance(updates["name"], str):
        updates["name"] = _clean_text(updates["name"], "name")
    if "summary" in updates and isinstance(updates["summary"], str):
        updates["summary"] = _clean_text(updates["summary"], "summary")
    updated = current.value.model_copy(update=updates)
    target_key = key
    if kind in STANDING_MEMORY_KINDS and updated.name != current.value.name:
        target_key = _standing_key_or_422(kind, updated.name) or key
    async with spend_charged_to(async_session_factory, user_id=user_id):
        await _bounded(
            "memory update",
            store.put(user_id=user_id, value=updated, key=target_key),
        )
        if target_key != key:
            await _bounded(
                "memory rename cleanup",
                store.delete(user_id=user_id, kind=kind, key=key),
            )
    return MemoryItem.model_validate(
        {"key": target_key, "value": updated.model_dump(mode="python")}
    )


@router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    key: str,
    kind: Annotated[MemoryKind, Query()],
    store: MemoryStoreDep,
    user_id: CurrentUser,
) -> Response:
    current = await _bounded(
        "memory lookup",
        store.get(user_id=user_id, kind=kind, key=key),
    )
    if current is None:
        raise HTTPException(status_code=404, detail="memory not found")
    await _bounded(
        "memory delete",
        store.delete(user_id=user_id, kind=kind, key=key),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
