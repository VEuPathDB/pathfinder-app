"""A seeded study is published only where the seed says, whatever a catalog sync left."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from veupathdb_mcp.embeddings import ExperimentCardRow, embedding_session

from strategist.tests._support.published_studies import (
    published_nowhere,
    published_on,
)

DATASET = "DS_53f554ec6a"


async def _synced_on(site_id: str) -> None:
    async with embedding_session() as session:
        await session.merge(
            ExperimentCardRow(
                site_id=site_id,
                dataset_id=DATASET,
                card={"siteId": site_id, "datasetId": DATASET},
            )
        )
        await session.commit()


async def _sites() -> Sequence[str]:
    async with embedding_session() as session:
        return (
            (
                await session.execute(
                    select(ExperimentCardRow.site_id).where(
                        ExperimentCardRow.dataset_id == DATASET
                    )
                )
            )
            .scalars()
            .all()
        )


async def test_a_study_seeded_on_one_site_is_on_no_other(db_cleaner: None) -> None:
    del db_cleaner
    await _synced_on("plasmodb")

    async with published_on("vectorbase", DATASET, organism="Anopheles gambiae PEST"):
        held = list(await _sites())

    assert held == ["vectorbase"]
    assert list(await _sites()) == []


async def test_a_study_published_nowhere_is_on_no_site(db_cleaner: None) -> None:
    del db_cleaner
    await _synced_on("plasmodb")

    async with published_nowhere(DATASET):
        held = list(await _sites())

    assert held == []
