"""A memory-store call that never answers ends, and the turn keeps going."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from typing import Any
from uuid import uuid4

import pytest
from assistant_core.platform.config import RuntimeSettings, use_settings_source
from langgraph.runtime import Runtime
from langgraph.store.postgres.aio import AsyncPostgresStore

from strategist.ai.graph import _lead_memory
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead import lead_memory_tools
from strategist.ai.lead.lead_memory_tools import (
    forget_memory,
    remember,
    search_memory,
)
from strategist.domain.strategy.session import StrategySession
from strategist.tests._support.database import no_database
from strategist.tests._support.logs import logged_events
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


class _StoreThatNeverAnswers(AsyncPostgresStore):
    """Stands in for the LangGraph store with a batch task that never resolves."""

    def __init__(self) -> None:
        """The store holds no connection and no batch task: every call waits."""
        self._task = None

    async def asearch(self, *args: Any, **kwargs: Any) -> list[Any]:
        del args, kwargs
        await asyncio.Event().wait()
        raise AssertionError

    async def aget(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs
        await asyncio.Event().wait()

    async def aput(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs
        await asyncio.Event().wait()


def _context(store: AsyncPostgresStore | None = None) -> Context:
    return Context(
        site_id="plasmodb",
        user_id=uuid4(),
        strategy_session=StrategySession(site_id="plasmodb"),
        db_session_factory=no_database,
        cancel_event=asyncio.Event(),
        memory_store=store or _StoreThatNeverAnswers(),
    )


def _state() -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_prompt="which kinases are essential",
    )


@pytest.fixture
def short_deadline() -> Generator[None]:
    use_settings_source(lambda: RuntimeSettings(memory_store_timeout_seconds=0.05))
    yield
    use_settings_source(RuntimeSettings)


async def test_retrieval_degrades_to_no_memories(
    short_deadline: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A store that never answers costs the turn its memories, not the turn."""
    del short_deadline
    runtime: Runtime[Context] = Runtime(context=_context())

    found = await _lead_memory.retrieve_memories(_state(), runtime)

    assert found == []
    assert logged_events(caplog.records) == [
        "memory retrieval timed out; the turn runs without memories"
    ]


async def test_the_index_degrades_to_no_counts(
    short_deadline: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A store that never answers leaves the turn nothing to recall by count."""
    del short_deadline
    runtime: Runtime[Context] = Runtime(context=_context())

    counted = await _lead_memory.memory_index(_state(), runtime)

    assert counted == {}
    assert logged_events(caplog.records) == ["memory index timed out"]


async def test_retrieval_gives_up_at_the_deadline(short_deadline: None) -> None:
    """Retrieval costs the turn the window, not the whole turn."""
    del short_deadline
    loop = asyncio.get_running_loop()
    started = loop.time()
    runtime: Runtime[Context] = Runtime(context=_context())

    await _lead_memory.retrieve_memories(_state(), runtime)
    elapsed = loop.time() - started

    assert 0.05 <= elapsed < 1.0


async def test_memory_tools_bound_timeouts_and_return_cleanly(
    short_deadline: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Timed-out search_memory, remember, and forget_memory return gracefully."""
    del short_deadline
    ctx = lead_run_context()
    ctx.deps.runtime = _context()
    monkeypatch.setattr(lead_memory_tools, "get_stream_writer", lambda: lambda _c: None)

    searched = await search_memory(ctx, "kinases")
    saved = await remember(
        ctx,
        kind="preference",
        name="Default organism",
        summary="P. falciparum 3D7",
        content={"organism": "P. falciparum 3D7"},
    )
    forgotten = await forget_memory(ctx, "Default organism", kind="preference")

    assert returned(searched, list) == []
    assert "timed out" in returned(saved, str)
    assert "timed out" in returned(forgotten, str)
