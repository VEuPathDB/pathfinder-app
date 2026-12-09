"""Unit tests for gold strategy materialization and caching."""

from __future__ import annotations

import datetime
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

import pytest
from veupathdb.domain.strategy import CombineOp
from veupathdb.wdk import (
    CombinedStepSpec,
    NewStepSpec,
    StrategyAPI,
    WDKIdentifier,
    WDKStepTree,
)

from strategist.devtools import benchmark_golds
from strategist.devtools.benchmark_golds import (
    ReadingTarget,
    build_gold_tree,
    derive_golds,
    materialize_reading,
)
from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
)
from strategist.evals.gold_cache import GoldCache
from strategist.evals.gold_tree import GoldReading, GoldStepSpec


class _FakeStrategyAPI:
    def __init__(self, *, fail_fetch: bool = False) -> None:
        self._next_id = 100
        self.created_steps: list[tuple[str, Any]] = []
        self.created_strategies: list[tuple[WDKStepTree, str, bool]] = []
        self.deleted_strategies: list[int] = []
        self.fail_fetch = fail_fetch

    async def create_step(
        self, spec: NewStepSpec, record_type: str, user_id: str | None = None
    ) -> WDKIdentifier:
        del record_type, user_id
        self._next_id += 1
        self.created_steps.append(("leaf", spec.search_name))
        return WDKIdentifier(id=self._next_id)

    async def create_combined_step(
        self, spec: CombinedStepSpec, record_type: str, user_id: str | None = None
    ) -> WDKIdentifier:
        del record_type, user_id
        self._next_id += 1
        self.created_steps.append(("combine", spec.boolean_operator.value))
        return WDKIdentifier(id=self._next_id)

    async def create_transform_step(
        self,
        spec: NewStepSpec,
        input_step_id: int,
        record_type: str = "transcript",
        *,
        user_id: str | None = None,
    ) -> WDKIdentifier:
        del input_step_id, record_type, user_id
        self._next_id += 1
        self.created_steps.append(("transform", spec.search_name))
        return WDKIdentifier(id=self._next_id)

    async def create_strategy(
        self,
        step_tree: WDKStepTree,
        name: str,
        *args: object,
        is_saved: bool = False,
        **kwargs: object,
    ) -> WDKIdentifier:
        del args, kwargs
        self.created_strategies.append((step_tree, name, is_saved))
        return WDKIdentifier(id=999)

    async def delete_strategy(
        self, strategy_id: int, user_id: str | None = None
    ) -> None:
        del user_id
        self.deleted_strategies.append(strategy_id)


async def test_build_gold_tree_constructs_combine_and_transform() -> None:
    api = _FakeStrategyAPI()
    tree = GoldStepSpec(
        search_name="GenesByOrthologs",
        parameters={"organism": '["Plasmodium vivax P01"]'},
        primary_input=GoldStepSpec(
            search_name="__combine__",
            operator=CombineOp.INTERSECT,
            primary_input=GoldStepSpec(search_name="GenesWithSignalPeptide"),
            secondary_input=GoldStepSpec(search_name="GenesByTransmembraneDomains"),
        ),
    )
    root_id, wdk_tree = await build_gold_tree(
        cast("StrategyAPI", api), "transcript", tree
    )
    assert root_id == 104
    assert wdk_tree.step_id == 104
    assert wdk_tree.primary_input is not None
    assert wdk_tree.primary_input.step_id == 103
    assert api.created_steps == [
        ("leaf", "GenesWithSignalPeptide"),
        ("leaf", "GenesByTransmembraneDomains"),
        ("combine", "INTERSECT"),
        ("transform", "GenesByOrthologs"),
    ]


async def test_materialize_reading_sweeps_strategy_even_on_fetch_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = _FakeStrategyAPI()

    async def _fail_fetch(strategy_api: object, step_id: int) -> list[str]:
        del strategy_api, step_id
        msg = "boom"
        raise RuntimeError(msg)

    monkeypatch.setattr(benchmark_golds, "get_strategy_api", lambda site_id: api)
    monkeypatch.setattr(benchmark_golds, "fetch_all_gene_ids", _fail_fetch)
    reading = GoldReading(tree=GoldStepSpec(search_name="GenesWithSignalPeptide"))
    target = ReadingTarget(
        case_name="case-1",
        reading_index=0,
        build="72",
        host="muharram.plasmodb.org",
    )
    with pytest.raises(RuntimeError, match="boom"):
        await materialize_reading("plasmodb", reading, target)
    assert api.deleted_strategies == [999]


async def test_derive_golds_writes_build_keyed_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    api = _FakeStrategyAPI()

    @asynccontextmanager
    async def _noop_ctx(*args: object, **kwargs: object) -> AsyncIterator[None]:
        del args, kwargs
        yield

    class _Site:
        base_url = "https://muharram.plasmodb.org/plasmo.amuharram/service"

    async def _fake_build(site_id: str) -> str:
        del site_id
        return "72"

    async def _fake_fetch(strategy_api: object, step_id: int) -> list[str]:
        del strategy_api, step_id
        return ["PF3D7_01", "PF3D7_02"]

    monkeypatch.setattr(benchmark_golds, "attach_application", _noop_ctx)
    monkeypatch.setattr(benchmark_golds, "attach_wdk_auth", _noop_ctx)
    monkeypatch.setattr(benchmark_golds, "get_strategy_api", lambda site_id: api)
    monkeypatch.setattr(benchmark_golds, "get_site", lambda site_id: _Site())
    monkeypatch.setattr(benchmark_golds, "site_build", _fake_build)
    monkeypatch.setattr(benchmark_golds, "fetch_all_gene_ids", _fake_fetch)

    case = EvalCase(
        name="case-gold",
        turns=["Find genes with signal peptide"],
        site_id="plasmodb",
        assistant_id="strategist",
        rationale="pins signal peptide",
        expected=ExpectedOutcome(
            builds_strategy=True,
            gold_readings=[
                GoldReading(tree=GoldStepSpec(search_name="GenesWithSignalPeptide"))
            ],
        ),
        gates=GatePlan(policy="auto"),
        provenance=CaseProvenance(
            site="plasmodb",
            assistant="strategist",
            origin="uat-flow",
            reference="uat/s1",
            added_at="2026-12-09",
        ),
    )
    cache = GoldCache(tmp_path)
    summary = await derive_golds([case], cache)
    assert summary.derived == 1
    assert summary.failed == 0
    loaded = cache.load("case-gold", "plasmodb", "72")
    assert len(loaded) == 1
    assert loaded[0].gene_ids == ["PF3D7_01", "PF3D7_02"]
    assert loaded[0].measured_on == datetime.datetime.now(tz=datetime.UTC).date()
    assert api.deleted_strategies == [999]
