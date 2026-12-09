"""Unit tests for WDK strategy cleanup after benchmark cases."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest
from veupathdb.errors import WDKError

from strategist.devtools import benchmark_sweep
from strategist.devtools.benchmark_sweep import sweep_case_strategies
from strategist.persistence.models import ConversationStrategyView


async def test_sweep_case_strategies_dedups_and_ignores_404(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deleted: list[int] = []

    class _FakeAPI:
        async def delete_strategy(self, strategy_id: int) -> None:
            if strategy_id == 22:
                detail = "gone"
                raise WDKError(detail, status=404)
            deleted.append(strategy_id)

    @asynccontextmanager
    async def _noop_ctx(*args: object, **kwargs: object) -> AsyncIterator[None]:
        del args, kwargs
        yield

    c1, c2, c3, c4 = uuid4(), uuid4(), uuid4(), uuid4()
    views = {
        c1: ConversationStrategyView(wdk_strategy_id=11),
        c2: ConversationStrategyView(wdk_strategy_id=11),
        c3: ConversationStrategyView(wdk_strategy_id=22),
        c4: ConversationStrategyView(wdk_strategy_id=None),
    }

    async def _persisted(cid: UUID) -> ConversationStrategyView:
        return views[cid]

    monkeypatch.setattr(benchmark_sweep, "attach_application", _noop_ctx)
    monkeypatch.setattr(benchmark_sweep, "attach_wdk_auth", _noop_ctx)
    monkeypatch.setattr(benchmark_sweep, "get_strategy_api", lambda site_id: _FakeAPI())
    monkeypatch.setattr(benchmark_sweep, "persisted_strategy", _persisted)

    count = await sweep_case_strategies("plasmodb", [c1, c2, c3, c4], wdk_token="tok")
    assert count == 1
    assert deleted == [11]
