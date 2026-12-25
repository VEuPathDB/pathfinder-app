"""Unit tests verifying worker startup primes LangGraph checkpointer and memory store."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from strategist.jobs import worker as worker_module
from strategist.jobs.worker import amain
from strategist.persistence.repositories.audit import AuditRepository


@contextlib.asynccontextmanager
async def _noop_open() -> AsyncIterator[None]:
    yield


async def test_prime_langgraph_stores_opens_checkpointer_and_memory_store() -> None:
    """``_prime_langgraph_stores`` enters both LangGraph store context managers once."""
    entered: list[tuple[str, str, tuple[type, ...] | None]] = []

    @contextlib.asynccontextmanager
    async def _record_checkpointer(
        database_url: str, *, checkpoint_types: tuple[type, ...] = ()
    ) -> AsyncIterator[None]:
        entered.append(("checkpointer", database_url, checkpoint_types))
        yield

    @contextlib.asynccontextmanager
    async def _record_memory_store(database_url: str) -> AsyncIterator[None]:
        entered.append(("memory_store", database_url, None))
        yield

    with (
        patch.object(worker_module, "lifespan_checkpointer", _record_checkpointer),
        patch.object(worker_module, "lifespan_memory_store", _record_memory_store),
    ):
        await worker_module._prime_langgraph_stores(
            "postgresql+asyncpg://u@h/db", (int,)
        )

    assert entered == [
        ("checkpointer", "postgresql+asyncpg://u@h/db", (int,)),
        ("memory_store", "postgresql+asyncpg://u@h/db", None),
    ]


async def test_amain_primes_langgraph_stores_before_serving_workers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker startup primes LangGraph stores before procrastinate workers pull turns."""
    order: list[str] = []

    async def _fake_prime(
        _database_url: str, _checkpoint_types: tuple[type, ...]
    ) -> None:
        order.append("prime")

    def _make_worker(**kwargs: Any) -> MagicMock:
        name = f"{kwargs['name']}-run" if "name" in kwargs else "run"
        w = MagicMock()
        w.worker_id = 7
        w.run = AsyncMock(side_effect=lambda: order.append(name))
        return w

    async def _no_audits(*_args: object) -> list[object]:
        return []

    def _fake_heartbeat(**_kwargs: Any) -> MagicMock:
        hb = MagicMock()
        hb.start = MagicMock()
        hb.stop = MagicMock()
        return hb

    app = MagicMock()
    app.open_async = MagicMock(side_effect=_noop_open)
    app.perform_import_paths = MagicMock()
    registry = MagicMock()
    registry.checkpoint_types = MagicMock(return_value=(dict,))
    registry.ids = MagicMock(return_value=())

    def _noop(*_args: object, **_kwargs: object) -> None:
        return None

    async def _noop_async(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(worker_module, "procrastinate_app", app)
    for attr in (
        "setup_logging",
        "setup_observability",
        "shutdown_observability",
        "shutdown_langfuse",
        "install_procrastinate_redaction",
        "serve_metrics",
        "set_observer",
        "install_search_line",
        "install_strategy_line",
        "register_all_tools",
        "install_admitted_sources",
        "install_assistant_registry",
    ):
        monkeypatch.setattr(worker_module, attr, _noop)
    monkeypatch.setattr(worker_module, "settle_catalog_tasks", _noop_async)
    monkeypatch.setattr(AuditRepository, "resumable_runs", _no_audits)
    monkeypatch.setattr(worker_module, "admitted_tool_sources", list)
    monkeypatch.setattr(worker_module, "postgres_beat_writer", lambda *_a, **_kw: "w")
    monkeypatch.setattr(worker_module, "get_assistant_registry", lambda: registry)
    monkeypatch.setattr(worker_module, "Worker", _make_worker)
    monkeypatch.setattr(worker_module, "HeartbeatThread", _fake_heartbeat)

    @contextlib.asynccontextmanager
    async def _noop_store(*_args: object, **_kwargs: object) -> AsyncIterator[None]:
        yield

    monkeypatch.setattr(worker_module, "lifespan_checkpointer", _noop_store)
    monkeypatch.setattr(worker_module, "lifespan_memory_store", _noop_store)
    monkeypatch.setattr(worker_module, "_prime_langgraph_stores", _fake_prime)
    monkeypatch.setattr(
        worker_module,
        "get_settings",
        lambda: MagicMock(
            worker_concurrency=2,
            audit_concurrency=1,
            worker_lock_pool_size=1,
            worker_lock_pool_overflow=3,
            worker_heartbeat_interval_seconds=5.0,
            database_url="postgresql+asyncpg://u@h/db",
            search_line_pool_size=1,
            search_line_max_overflow=1,
            search_line_pool_timeout_seconds=None,
            strategy_line_pool_size=1,
            strategy_line_max_overflow=1,
            strategy_line_pool_timeout_seconds=None,
            input_screening_enabled=False,
            metrics_port=9100,
            metrics_addr="127.0.0.1",
        ),
    )
    await amain()

    assert order[0] == "prime"
    assert set(order[1:]) == {"run", "background-run", "audit-run"}
