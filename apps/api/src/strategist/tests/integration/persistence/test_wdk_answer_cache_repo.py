"""Integration tests for Postgres WDK answer cache upsert, pruning, and eviction."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from strategist.persistence.models import WdkAnswerCache
from strategist.persistence.repositories.wdk_answer_cache import (
    MAX_CACHED_PAYLOAD_BYTES,
    get_cached_wdk_answer,
    prune_wdk_answer_cache,
    put_cached_wdk_answer,
)

pytestmark = pytest.mark.usefixtures("db_cleaner")


async def test_put_get_prune_and_evict_wdk_answer_cache(db_engine: AsyncEngine) -> None:
    factory = async_sessionmaker(db_engine, expire_on_commit=False)

    async with factory() as session:
        assert (
            await put_cached_wdk_answer(
                session,
                site_id="plasmodb",
                build_number="70",
                cache_key="old",
                kind="probe",
                payload_gz=b"old-bytes",
            )
            is True
        )
        assert (
            await put_cached_wdk_answer(
                session,
                site_id="plasmodb",
                build_number="71",
                cache_key="k1",
                kind="probe",
                payload_gz=b"v1",
            )
            is True
        )
        assert (
            await put_cached_wdk_answer(
                session,
                site_id="plasmodb",
                build_number="71",
                cache_key="k2",
                kind="probe",
                payload_gz=b"v2",
            )
            is True
        )
        assert (
            await put_cached_wdk_answer(
                session,
                site_id="plasmodb",
                build_number="71",
                cache_key="too-big",
                kind="probe",
                payload_gz=b"x" * (MAX_CACHED_PAYLOAD_BYTES + 1),
            )
            is False
        )
        await session.execute(
            update(WdkAnswerCache)
            .where(WdkAnswerCache.cache_key == "k1")
            .values(last_accessed_at=datetime.now(UTC) - timedelta(hours=2))
        )
        await session.commit()

    async with factory() as session:
        assert (
            await get_cached_wdk_answer(
                session, site_id="plasmodb", build_number="71", cache_key="k1"
            )
            == b"v1"
        )
        removed = await prune_wdk_answer_cache(
            session,
            site_id="plasmodb",
            current_build="71",
            max_entries_per_site=1,
        )
        await session.commit()

    assert removed == 2
    async with factory() as session:
        assert (
            await get_cached_wdk_answer(
                session, site_id="plasmodb", build_number="70", cache_key="old"
            )
            is None
        )
        # k1 was touched when read above, so k2 (older) was evicted.
        assert (
            await get_cached_wdk_answer(
                session, site_id="plasmodb", build_number="71", cache_key="k1"
            )
            == b"v1"
        )
        assert (
            await get_cached_wdk_answer(
                session, site_id="plasmodb", build_number="71", cache_key="k2"
            )
            is None
        )
