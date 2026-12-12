"""The wire's memory value against the one the runtime stores."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from assistant_core.memory import schemas
from assistant_core.memory.store import MemoryStore, StoredMemory
from fastapi import HTTPException

from strategist.domain.memory import MEMORY_KINDS
from strategist.tests._support.recording_memory_store import RecordingMemoryStore
from strategist.transport.http.routers import memories as memories_router
from strategist.transport.http.schemas.memories import (
    MemoryCreateRequest,
    MemoryItem,
    MemoryListResponse,
    MemoryValue,
)


def test_the_wire_carries_every_field_the_runtime_stores() -> None:
    """A field the runtime adds is published here or the release fails."""
    assert set(MemoryValue.model_fields) == set(schemas.MemoryValue.model_fields)


def test_the_wire_publishes_this_products_kinds() -> None:
    """The runtime accepts any name; the wire names the five this product writes."""
    schema = MemoryValue.model_json_schema()

    assert schema["properties"]["kind"]["enum"] == list(MEMORY_KINDS)


def test_the_gene_set_kind_names_a_note_and_not_a_workbench_gene_set() -> None:
    """A kind the model can read as the workbench save is a kind it will misuse."""
    assert "gene_set_note" in MEMORY_KINDS
    assert "gene_set" not in MEMORY_KINDS


def test_the_listing_carries_one_bucket_per_kind() -> None:
    buckets = {
        name
        for name, field in MemoryListResponse.model_fields.items()
        if field.annotation == list[MemoryItem]
    }

    assert buckets == {
        "gene_set_notes",
        "strategies",
        "preferences",
        "knowledge",
        "cases",
    }
    assert len(buckets) == len(MEMORY_KINDS)


def test_a_stored_memory_reads_onto_the_wire_model() -> None:
    stored = schemas.MemoryValue(
        kind="case",
        name="kinome size",
        summary="142 kinases",
        content={"count": 142},
        created_at=datetime(2026, 9, 11, tzinfo=UTC),
    )

    wire = MemoryValue.model_validate(stored, from_attributes=True)

    assert (wire.kind, wire.name, wire.content) == (
        "case",
        "kinome size",
        {"count": 142},
    )


@asynccontextmanager
async def _no_spend(*args: object, **kwargs: object) -> AsyncIterator[None]:
    del args, kwargs
    yield


async def test_search_route_reranks_across_kinds_without_starving_later_buckets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(memories_router, "spend_charged_to", _no_spend)
    user_id = uuid4()

    class _RankedStore(MemoryStore):
        async def semantic_search(
            self, *, user_id: Any, kind: str, query: str, top_k: int = 8
        ) -> list[StoredMemory]:
            del user_id, query, top_k
            if kind == "gene_set_note":
                return [
                    StoredMemory(
                        key=f"gs-{i}",
                        score=0.2,
                        value=schemas.MemoryValue(
                            kind="gene_set_note",
                            name=f"Set {i}",
                            summary="weak match",
                            site_id="plasmodb",
                            content={},
                            created_at=datetime.now(UTC),
                        ),
                    )
                    for i in range(10)
                ]
            if kind == "preference":
                return [
                    StoredMemory(
                        key="default-organism",
                        score=0.95,
                        value=schemas.MemoryValue(
                            kind="preference",
                            name="Default organism",
                            summary="Plasmodium falciparum 3D7",
                            site_id=None,
                            content={},
                            created_at=datetime.now(UTC),
                        ),
                    )
                ]
            return []

    store = _RankedStore(store=RecordingMemoryStore())
    found = await memories_router.search_memories(store, user_id, q="falciparum")

    assert found.hits[0].key == "default-organism"
    assert found.hits[0].value.kind == "preference"


async def test_create_route_rejects_blank_name_and_punctuation_preference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(memories_router, "spend_charged_to", _no_spend)
    store = MemoryStore(store=RecordingMemoryStore())
    user_id = uuid4()

    with pytest.raises(HTTPException) as blank_exc:
        await memories_router.create_memory(
            MemoryCreateRequest(kind="knowledge", name="   ", summary="valid"),
            store,
            user_id,
        )
    assert blank_exc.value.status_code == 422

    with pytest.raises(HTTPException) as punct_exc:
        await memories_router.create_memory(
            MemoryCreateRequest(kind="preference", name="???", summary="valid"),
            store,
            user_id,
        )
    assert punct_exc.value.status_code == 422
