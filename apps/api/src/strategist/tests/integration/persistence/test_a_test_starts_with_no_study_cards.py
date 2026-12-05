from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine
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
