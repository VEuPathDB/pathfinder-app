"""Tests for the operation-based strategy edit tool.

An edit states the base revision it works from. The revision fingerprint covers
strategy inputs only, so a refreshed count does not read as an edit.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.strategy import flatten_tree

from strategist.ai.tools.standalone.stated_typing import StatedStepNode
from strategist.ai.tools.standalone.strategy import build_strategy
from strategist.domain.strategy.build_outcome import BuildOutcome
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.eda.analysis_kinds import (
    AnalysisDocumentError,
)
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests.unit.ai.tools._strategy_edit_stubs import ctx, leaf, seed
from strategist.tests.unit.ai.tools.conftest import agent_run_context

Build = Callable[..., Awaitable[BuildOutcome]]


def _outcome() -> BuildOutcome:
    return BuildOutcome(wdk_strategy_id=1)


def _pin_build(monkeypatch: pytest.MonkeyPatch, build: Build) -> None:
    monkeypatch.setattr(
        "strategist.ai.tools.standalone.strategy.build_the_tree",
        build,
    )


class TestBuildStrategyNoLongerClobbersSilently:
    async def test_replacing_a_non_empty_strategy_needs_the_revision(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A whole-graph replacement over an existing strategy needs the
        revision."""
        run = ctx(seed(leaf("step_a"), {}))
        built: list[dict[str, object]] = []

        async def _build(**kwargs: object) -> BuildOutcome:
            built.append(kwargs)
            msg = "build must not run"
            raise AssertionError(msg)

        _pin_build(monkeypatch, _build)

        with pytest.raises(ModelRetry):
            await build_strategy(
                run, root=StatedStepNode(id="step_b", search_name="GenesByTaxon")
            )

        assert built == []

    async def test_the_conflict_points_at_the_cheaper_tool(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        deps = seed(leaf("step_a"), {})
        graph = deps.strategy_session.graph
        assert graph is not None
        run = ctx(deps)

        with pytest.raises(ModelRetry) as caught:
            await build_strategy(
                run, root=StatedStepNode(id="step_b", search_name="GenesByTaxon")
            )

        assert "update_leaf_params" in str(caught.value)
        assert strategy_revision(graph.to_strategy_ast()) in str(caught.value)

    async def test_an_empty_strategy_needs_no_revision(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A build over an empty strategy overwrites nothing."""
        graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
        session = StrategySession(site_id="plasmodb")
        session.add_graph(graph)
        run = agent_run_context(strategy_session=session, tool_call_id="call_test")
        built: list[dict[str, object]] = []

        async def _build(**kwargs: object) -> BuildOutcome:
            built.append(kwargs)
            return _outcome()

        _pin_build(monkeypatch, _build)

        await build_strategy(
            run, root=StatedStepNode(id="step_a", search_name="GenesByTaxon")
        )

        assert len(built) == 1

    async def test_a_zero_gene_build_reports_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A strategy that returns no genes is the failure the reader must see."""
        graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
        session = StrategySession(site_id="plasmodb")
        session.add_graph(graph)
        run = agent_run_context(strategy_session=session, tool_call_id="call_test")

        async def _build(**kwargs: object) -> BuildOutcome:
            del kwargs
            graph.steps = flatten_tree(leaf("step_a"))
            graph.recompute_roots()
            run.deps.strategy_session.sync_state = WDKSyncState(
                wdk_step_ids={"step_a": 901}, step_counts={"step_a": 0}
            )
            return _outcome()

        _pin_build(monkeypatch, _build)

        returned = await build_strategy(
            run, root=StatedStepNode(id="step_a", search_name="GenesByTaxon")
        )

        summaries = [
            (chunk.data["result"], chunk.data["status"])
            for chunk in returned.metadata
            if isinstance(chunk, DataChunk) and chunk.type == "data-tool-summary"
        ]
        assert summaries == [("1 step, 0 records", "empty")]

    async def test_a_build_nobody_measured_says_the_count_is_not_available(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A root whose push failed carries no number, so the build reports none."""
        graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
        session = StrategySession(site_id="plasmodb")
        session.add_graph(graph)
        run = agent_run_context(strategy_session=session, tool_call_id="call_test")

        async def _build(**kwargs: object) -> BuildOutcome:
            del kwargs
            return BuildOutcome(wdk_strategy_id=1)

        _pin_build(monkeypatch, _build)

        returned = await build_strategy(
            run, root=StatedStepNode(id="step_a", search_name="GenesByTaxon")
        )

        summaries = [
            (chunk.data["result"], chunk.data["status"])
            for chunk in returned.metadata
            if isinstance(chunk, DataChunk) and chunk.type == "data-tool-summary"
        ]
        assert summaries == [("0 steps, count not available", "warn")]

    async def test_the_matching_revision_allows_a_deliberate_replacement(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        deps = seed(leaf("step_a"), {})
        graph = deps.strategy_session.graph
        assert graph is not None
        run = ctx(deps)
        built: list[dict[str, object]] = []

        async def _build(**kwargs: object) -> BuildOutcome:
            built.append(kwargs)
            return _outcome()

        _pin_build(monkeypatch, _build)

        await build_strategy(
            run,
            root=StatedStepNode(id="step_b", search_name="GenesByTaxon"),
            base_revision=strategy_revision(graph.to_strategy_ast()),
        )

        assert len(built) == 1


async def test_a_build_that_writes_an_analysis_document_is_routed_to_the_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    session = StrategySession(site_id="plasmodb")
    session.add_graph(graph)
    run = agent_run_context(strategy_session=session)

    async def _build(**kwargs: object) -> BuildOutcome:
        del kwargs
        raise AnalysisDocumentError(["GenesByEdaSubset"])

    _pin_build(monkeypatch, _build)

    with pytest.raises(ProblemsRefusal) as refused:
        await build_strategy(
            run, root=StatedStepNode(id="step_a", search_name="GenesByTaxon")
        )

    routed = (
        "GenesByEdaSubset reads a study analysis document, and Strategist writes "
        "that document from the conversation's open analysis. Place the analysis's "
        "genes in the strategy with export_study_subset or export_de_genes, or "
        "recut an export the strategy holds with placement replace."
    )
    assert [p.sentence for p in refused.value.problems.found] == [routed]


async def test_another_document_on_a_held_export_is_routed_to_keep_the_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = StrategyGraph(graph_id="g1", name="g", site_id="plasmodb")
    session = StrategySession(site_id="plasmodb")
    session.add_graph(graph)
    run = agent_run_context(strategy_session=session)

    async def _build(**kwargs: object) -> BuildOutcome:
        del kwargs
        raise AnalysisDocumentError(["GenesByEdaSubset"], held={"GenesByEdaSubset"})

    _pin_build(monkeypatch, _build)

    with pytest.raises(ProblemsRefusal) as refused:
        await build_strategy(
            run, root=StatedStepNode(id="step_a", search_name="GenesByTaxon")
        )

    kept = (
        "GenesByEdaSubset reads a study analysis document, and Strategist writes "
        "that document from the conversation's open analysis. The strategy holds "
        "a step on this search that an export wrote: keep that step as it is, and "
        "change the steps around it with update_leaf_params or delete_step "
        "instead of restating it."
    )
    assert [p.sentence for p in refused.value.problems.found] == [kept]
