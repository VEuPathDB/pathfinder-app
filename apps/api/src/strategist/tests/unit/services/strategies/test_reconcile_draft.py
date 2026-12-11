"""Unit tests for post-commit draft reconciliation and tree_build count sync."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.parameters import StringValue
from veupathdb.wdk import WDKStrategyDetails

from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies import live_counts, tree_build
from strategist.services.strategies.context import StrategyMutationContext
from strategist.services.strategies.reconcile_draft import (
    DraftReconciliation,
    reconcile_committed_draft,
)
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.services.strategies.tree_build import build_the_tree
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api, leaf


class TestReconcileCommittedDraft:
    def test_exact_match_produces_matched_with_no_flags_or_diffs(self) -> None:
        result = reconcile_committed_draft(
            draft_counts={"step_a": 42, "step_root": 10},
            actual_counts={"step_a": 42, "step_root": 10},
        )
        assert isinstance(result, DraftReconciliation)
        assert result.matched is True
        assert result.flags == []
        assert result.diffs == {}

    def test_drift_or_missing_actual_count_records_diffs_and_flags(self) -> None:
        result = reconcile_committed_draft(
            draft_counts={"step_a": 42, "step_b": 10, "step_root": 5},
            actual_counts={"step_a": 42, "step_b": 12, "step_root": None},
        )
        assert result.matched is False
        assert result.diffs == {"step_b": (10, 12), "step_root": (5, None)}
        assert len(result.flags) == 2
        assert all(
            f.kind == "count_drift" and f.severity == "warn" for f in result.flags
        )
        dumped = result.model_dump(by_alias=True, mode="json")
        assert dumped["matched"] is False
        assert dumped["diffs"]["step_b"] == [10, 12]


class TestTreeBuildSyncsCountsFromWdk:
    @pytest.mark.asyncio
    async def test_build_the_tree_populates_step_counts_and_zero_step_ids_from_wdk(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = install_stub_api(monkeypatch)
        monkeypatch.setattr(tree_build, "read_the_unread_kinds", AsyncMock())

        async def _live_strategy(strategy_id: int) -> WDKStrategyDetails:
            step_id = next(iter(api.wdk.steps))
            return WDKStrategyDetails.model_validate(
                {
                    "strategyId": strategy_id,
                    "name": "Taxon",
                    "rootStepId": step_id,
                    "stepTree": {"stepId": step_id},
                    "steps": {
                        str(step_id): {
                            "id": step_id,
                            "searchName": "GenesByTaxon",
                            "searchConfig": {"parameters": {}},
                            "estimatedSize": 0,
                        }
                    },
                }
            )

        monkeypatch.setattr(api, "get_strategy", _live_strategy)
        monkeypatch.setattr(live_counts, "get_strategy_api", lambda _site_id: api)

        graph = StrategyGraph("g1", "Taxon", "plasmodb")
        graph.record_type = "transcript"
        session = StrategySession(site_id="plasmodb")
        session.graph = graph

        outcome = await build_the_tree(
            deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
            root=leaf("step_a", {"organism": StringValue(value="P. falciparum 3D7")}),
        )

        sync_state = ensure_sync_state(session)
        assert sync_state.step_counts == {"step_a": 0}
        assert outcome.zero_step_ids == ["step_a"]

    @pytest.mark.asyncio
    async def test_build_the_tree_reconciles_against_draft_counts_via_sync_state(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = install_stub_api(monkeypatch)
        monkeypatch.setattr(tree_build, "read_the_unread_kinds", AsyncMock())

        async def _live_strategy(strategy_id: int) -> WDKStrategyDetails:
            step_id = next(iter(api.wdk.steps))
            return WDKStrategyDetails.model_validate(
                {
                    "strategyId": strategy_id,
                    "name": "Taxon",
                    "rootStepId": step_id,
                    "stepTree": {"stepId": step_id},
                    "steps": {
                        str(step_id): {
                            "id": step_id,
                            "searchName": "GenesByTaxon",
                            "searchConfig": {"parameters": {}},
                            "estimatedSize": 123,
                        }
                    },
                }
            )

        monkeypatch.setattr(api, "get_strategy", _live_strategy)
        monkeypatch.setattr(live_counts, "get_strategy_api", lambda _site_id: api)

        graph = StrategyGraph("g1", "Taxon", "plasmodb")
        graph.record_type = "transcript"
        session = StrategySession(site_id="plasmodb")
        session.graph = graph

        await build_the_tree(
            deps=StrategyMutationContext(site_id="plasmodb", strategy_session=session),
            root=leaf("step_a", {"organism": StringValue(value="P. falciparum 3D7")}),
        )

        sync_state = ensure_sync_state(session)
        reconciled = reconcile_committed_draft({"step_a": 120}, sync_state.step_counts)
        assert reconciled.matched is False
        assert reconciled.diffs == {"step_a": (120, 123)}
