"""Persistence operations for build-keyed anonymous WDK answer cache rows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import CursorResult, delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from strategist.persistence.models import WdkAnswerCache

MAX_CACHED_PAYLOAD_BYTES = 4 * 1024 * 1024
_TOUCH_INTERVAL = timedelta(hours=1)


async def get_cached_wdk_answer(
    session: AsyncSession,
    *,
    site_id: str,
    build_number: str,
    cache_key: str,
) -> bytes | None:
    """Return compressed payload bytes for a cached entry, touching stale timestamps."""
    stmt = select(
        WdkAnswerCache.payload_gz,
        WdkAnswerCache.last_accessed_at,
    ).where(
        WdkAnswerCache.site_id == site_id,
        WdkAnswerCache.build_number == build_number,
        WdkAnswerCache.cache_key == cache_key,
    )
    row = (await session.execute(stmt)).one_or_none()
    if row is None:
        return None
    payload_gz, last_accessed_at = row
    now = datetime.now(UTC)
    if (now - last_accessed_at) >= _TOUCH_INTERVAL:
        await session.execute(
            update(WdkAnswerCache)
            .where(
                WdkAnswerCache.site_id == site_id,
                WdkAnswerCache.build_number == build_number,
                WdkAnswerCache.cache_key == cache_key,
            )
            .values(last_accessed_at=now)
        )
    return bytes(payload_gz)


async def put_cached_wdk_answer(
    session: AsyncSession,
    *,
    site_id: str,
    build_number: str,
    cache_key: str,
    kind: str,
    payload_gz: bytes,
) -> bool:
    """Upsert compressed payload bytes; skip payloads larger than the size cap."""
    byte_size = len(payload_gz)
    if byte_size > MAX_CACHED_PAYLOAD_BYTES:
        return False
    now = datetime.now(UTC)
    stmt = pg_insert(WdkAnswerCache).values(
        site_id=site_id,
        build_number=build_number,
        cache_key=cache_key,
        kind=kind,
        payload_gz=payload_gz,
        byte_size=byte_size,
        created_at=now,
        last_accessed_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[
            WdkAnswerCache.site_id,
            WdkAnswerCache.build_number,
            WdkAnswerCache.cache_key,
        ],
        set_={
            "kind": kind,
            "payload_gz": payload_gz,
            "byte_size": byte_size,
            "last_accessed_at": now,
        },
    )
    await session.execute(stmt)
    return True


async def prune_wdk_answer_cache(
    session: AsyncSession,
    *,
    site_id: str,
    current_build: str,
    max_entries_per_site: int = 2_000,
) -> int:
    """Drop stale builds for ``site_id`` and trim oldest rows past the cap."""
    stale_result = cast(
        "CursorResult[tuple[()]]",
        await session.execute(
            delete(WdkAnswerCache).where(
                WdkAnswerCache.site_id == site_id,
                WdkAnswerCache.build_number != current_build,
            )
        ),
    )
    removed = int(stale_result.rowcount or 0)
    keep_keys = (
        select(WdkAnswerCache.cache_key)
        .where(
            WdkAnswerCache.site_id == site_id,
            WdkAnswerCache.build_number == current_build,
        )
        .order_by(
            WdkAnswerCache.last_accessed_at.desc(),
            WdkAnswerCache.cache_key.asc(),
        )
        .offset(max_entries_per_site)
    )
    overflow_result = cast(
        "CursorResult[tuple[()]]",
        await session.execute(
            delete(WdkAnswerCache).where(
                WdkAnswerCache.site_id == site_id,
                WdkAnswerCache.build_number == current_build,
                WdkAnswerCache.cache_key.in_(keep_keys),
            )
        ),
    )
    removed += int(overflow_result.rowcount or 0)
    return removed
