from __future__ import annotations

import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine
from veupathdb_mcp.catalog import get_discovery_service
from veupathdb_mcp.embeddings import (
    EmbeddingIndexEntry,
    ExperimentCardRow,
    embedding_session,
)

from strategist.tests._support.catalog_writes import clear_catalog_writes


async def _held() -> tuple[int, int]:
    async with embedding_session() as session:
        cards = await session.scalar(
            select(func.count()).select_from(ExperimentCardRow)
        )
        entries = await session.scalar(
            select(func.count()).select_from(EmbeddingIndexEntry)
        )
    return cards or 0, entries or 0


async def test_a_test_starts_with_no_study_cards() -> None:
    assert await _held() == (0, 0)


async def test_the_rows_a_catalog_load_writes_are_cleared(
    db_engine: AsyncEngine,
) -> None:
    async with embedding_session() as session:
        session.add(
            ExperimentCardRow(
                site_id="plasmodb",
                dataset_id="DS_53f554ec6a",
                card={"siteId": "plasmodb", "datasetId": "DS_53f554ec6a"},
            )
        )
        session.add(
            EmbeddingIndexEntry(
                index_id="experiments:plasmodb",
                entry_id="DS_53f554ec6a",
                content_hash="0" * 64,
            )
        )
        await session.commit()
    assert await _held() == (1, 1)

    await clear_catalog_writes(db_engine)

    assert await _held() == (0, 0)


async def test_a_running_catalog_sync_is_awaited_before_the_tables_clear(
    db_engine: AsyncEngine,
) -> None:
    started = asyncio.Event()

    async def late_sync() -> None:
        started.set()
        await asyncio.sleep(0.05)
        async with embedding_session() as session:
            session.add(
                ExperimentCardRow(
                    site_id="plasmodb",
                    dataset_id="DS_53f554ec6a",
                    card={"siteId": "plasmodb", "datasetId": "DS_53f554ec6a"},
                )
            )
            await session.commit()

    sync = get_discovery_service().tasks.spawn(late_sync(), name="late-sync")
    await started.wait()

    await clear_catalog_writes(db_engine)

    assert sync.done()
    assert await _held() == (0, 0)
