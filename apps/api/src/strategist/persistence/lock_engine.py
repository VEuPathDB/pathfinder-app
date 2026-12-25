"""Shared advisory-lock engine decoupled from the request connection pool."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager

import sqlalchemy.exc
from assistant_core.platform.logging import get_logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    create_async_engine,
)

from strategist.platform.config import get_settings
from strategist.platform.thread_refusals import ThreadBusyError

__all__ = [
    "HOLD_IDLE_SECONDS",
    "HOLD_WAIT_SECONDS",
    "advisory_xact_lock",
    "close_lock_engine",
    "configure_lock_engine",
    "lock_engine",
]

logger = get_logger(__name__)

HOLD_WAIT_SECONDS = 45.0
HOLD_IDLE_SECONDS = 120.0
_RETRY_SECONDS = 0.1
_IDLE_BOUND = text(
    "SELECT set_config('idle_in_transaction_session_timeout', :bound, true)",
)
_TRY_FOR_THE_TRANSACTION = text(
    "SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))",
)


class _LockEngine:
    engine: AsyncEngine | None = None
    pool_size: int | None = None
    max_overflow: int | None = None


def configure_lock_engine(*, pool_size: int, max_overflow: int) -> None:
    """Override default lock pool bounds before the engine is first opened."""
    _LockEngine.pool_size = pool_size
    _LockEngine.max_overflow = max_overflow


def lock_engine() -> AsyncEngine:
    if _LockEngine.engine is None:
        settings = get_settings()
        pool_size = (
            settings.lock_pool_size
            if _LockEngine.pool_size is None
            else _LockEngine.pool_size
        )
        max_overflow = (
            settings.lock_pool_overflow
            if _LockEngine.max_overflow is None
            else _LockEngine.max_overflow
        )
        _LockEngine.engine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=pool_size,
            max_overflow=max_overflow,
            pool_timeout=HOLD_WAIT_SECONDS,
        )
    return _LockEngine.engine


async def close_lock_engine() -> None:
    if _LockEngine.engine is not None:
        await _LockEngine.engine.dispose()
        _LockEngine.engine = None


async def _take(
    connection: AsyncConnection,
    key: str,
    deadline: float,
) -> None:
    while not await connection.scalar(_TRY_FOR_THE_TRANSACTION, {"key": key}):
        if asyncio.get_running_loop().time() >= deadline:
            raise ThreadBusyError
        await asyncio.sleep(_RETRY_SECONDS)


async def _release(
    connection: AsyncConnection,
    end: Callable[[], Awaitable[None]],
    key: str,
    *,
    log_event: str,
    log_fields: Mapping[str, str],
) -> None:
    try:
        await asyncio.shield(end())
    except asyncio.CancelledError:
        await connection.invalidate()
        raise
    except Exception as exc:
        await connection.invalidate()
        fields = dict(log_fields) if log_fields else {"lock_key": key}
        logger.warning(
            log_event,
            **fields,
            error=type(exc).__name__,
            exc_info=True,
        )


@asynccontextmanager
async def _lock_connection(deadline: float) -> AsyncIterator[AsyncConnection]:
    connection = lock_engine().connect()
    try:
        async with asyncio.timeout_at(deadline):
            await connection.start()
    except (TimeoutError, sqlalchemy.exc.TimeoutError) as exhausted:
        raise ThreadBusyError from exhausted
    try:
        yield connection
    finally:
        await connection.close()


@asynccontextmanager
async def advisory_xact_lock(
    key: str,
    *,
    wait_seconds: float = HOLD_WAIT_SECONDS,
    idle_seconds: float = HOLD_IDLE_SECONDS,
    log_event: str = (
        "the advisory lock did not end cleanly; its connection is discarded"
    ),
    log_fields: Mapping[str, str] | None = None,
) -> AsyncIterator[None]:
    """Acquire a transaction-scoped advisory lock on the dedicated lock pool."""
    fields = {"lock_key": key} if log_fields is None else log_fields
    deadline = asyncio.get_running_loop().time() + wait_seconds
    async with _lock_connection(deadline) as connection:
        transaction = await connection.begin()
        try:
            await connection.execute(
                _IDLE_BOUND,
                {"bound": f"{round(idle_seconds * 1000)}ms"},
            )
            await _take(connection, key, deadline)
            yield
        except BaseException:
            await _release(
                connection,
                transaction.rollback,
                key,
                log_event=log_event,
                log_fields=fields,
            )
            raise
        await _release(
            connection,
            transaction.commit,
            key,
            log_event=log_event,
            log_fields=fields,
        )
