"""Unit tests for read-only strategy inspection and WDK import signatures."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ModelRetry
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKUserInfo

from strategist.ai.single import account_reads, restores
from strategist.ai.single.account_reads import InspectedStrategy, read_my_strategies
from strategist.ai.single.restores import insert_saved_strategy
from strategist.platform.errors import NotFoundError
from strategist.services.strategies import strategy_inspect
from strategist.services.strategies.insert_saved import ClonedSavedStrategy
from strategist.services.strategies.strategy_inspect import (
    _normalize_signature,
    clone_strategy_by_signature,
)
from strategist.tests._support.run_context import lead_run_context


def test_normalize_signature_accepts_full_import_url_and_rejects_junk() -> None:
    assert (
        _normalize_signature(
            "https://qa.hostdb.org/hostdb.qa/app/workspace/strategies/import/3bcdfd054250bb9f?selectedTab=summary"
        )
        == "3bcdfd054250bb9f"
    )
    assert _normalize_signature("3bcdfd054250bb9f") == "3bcdfd054250bb9f"
    with pytest.raises(NotFoundError, match="invalid strategy signature"):
        _normalize_signature("bad/sig/with spaces!")


async def test_clone_strategy_by_signature_cleans_up_temp_copy_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deleted: list[int] = []
    client = SimpleNamespace(
        post=AsyncMock(return_value={"id": 4242}),
    )
    api = SimpleNamespace(
        client=client,
        get_strategy=AsyncMock(side_effect=WDKError("boom", status=500)),
        delete_strategy=AsyncMock(side_effect=deleted.append),
    )
    monkeypatch.setattr(
        strategy_inspect,
        "fetch_current_user",
        AsyncMock(return_value=WDKUserInfo(id=99, email="a@b.org", is_guest=False)),
    )
    monkeypatch.setattr(strategy_inspect, "get_strategy_api", lambda _site: api)

    with pytest.raises(NotFoundError, match="could not read shared strategy"):
        await clone_strategy_by_signature("hostdb", "3bcdfd054250bb9f")

    assert deleted == [4242]
    client.post.assert_awaited_once_with(
        "/users/99/strategies",
        json={"sourceStrategySignature": "3bcdfd054250bb9f"},
        idempotent=False,
    )


async def test_read_my_strategies_inspects_signature_without_account_leave(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = InspectedStrategy(
        site_id="hostdb",
        wdk_strategy_id=4242,
        name="HcCat human expression",
        record_type="transcript",
        step_count=1,
        steps=[],
    )
    monkeypatch.setattr(account_reads, "inspect_strategy", AsyncMock(return_value=fake))
    monkeypatch.setattr(account_reads, "standing_leave", AsyncMock(return_value=False))
    ctx = lead_run_context()

    out = await read_my_strategies(
        ctx, site_id="hostdb", import_signature="3bcdfd054250bb9f"
    )
    assert out.return_value == fake

    with pytest.raises(ModelRetry, match="ask_to_read_the_account"):
        await read_my_strategies(ctx, site_id="hostdb", wdk_strategy_id=4242)

    with pytest.raises(ModelRetry, match="not both"):
        await read_my_strategies(
            ctx,
            site_id="hostdb",
            wdk_strategy_id=4242,
            import_signature="3bcdfd054250bb9f",
        )


async def test_insert_saved_strategy_accepts_exactly_one_identifier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context()
    with pytest.raises(ModelRetry, match="exactly one"):
        await insert_saved_strategy(ctx)
    with pytest.raises(ModelRetry, match="exactly one"):
        await insert_saved_strategy(
            ctx, saved_wdk_strategy_id=123, import_signature="3bcdfd054250bb9f"
        )

    cloned = ClonedSavedStrategy(
        root=StrategyStepNode(
            id="s1",
            search_name="GenesByText",
            display_name="Text search",
            parameters={"text_expression": StringValue(value="kinase")},
        ),
        name="Shared",
        record_type="transcript",
        wdk_strategy_id=99,
    )
    spy = AsyncMock(return_value=cloned)
    monkeypatch.setattr(restores, "clone_strategy_by_signature", spy)
    monkeypatch.setattr(restores, "written_tree", AsyncMock(return_value=None))

    ctx_approved = replace(ctx, tool_call_approved=True)
    await insert_saved_strategy(ctx_approved, import_signature="3bcdfd054250bb9f")
    spy.assert_awaited_once_with(ctx.deps.runtime.site_id, "3bcdfd054250bb9f")
