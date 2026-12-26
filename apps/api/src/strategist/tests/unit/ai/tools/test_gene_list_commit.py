"""Tests for commit_gene_list materializing Python ID lists into strategy steps."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from pydantic_ai import ApprovalRequired, ModelRetry
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb_mcp.wdk import (
    EmptyIdListError,
    IdListDataset,
    IdListStepCountError,
)

from strategist.ai.tools.standalone import gene_list_commit
from strategist.ai.tools.standalone.strategy import WrittenTree
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.tests._support.run_context import lead_run_context


def _written(root_count: int = 2) -> WrittenTree:
    return WrittenTree(
        payload={"ok": True, "rootCount": root_count, "wdkStrategyId": 42},
        chunks=[],
        size=f"{root_count} genes",
        status="ok",
    )


def _session_with_root(site_id: str = "plasmodb") -> StrategySession:
    session = StrategySession(site_id=site_id)
    graph = StrategyGraph("g1", "Existing", site_id)
    graph.steps = flatten_tree(StrategyStepNode(id="s1", search_name="GenesByText"))
    graph.recompute_roots()
    session.add_graph(graph)
    return session


async def test_commit_gene_list_dedupes_trims_and_creates_new_strategy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="plasmodb")
    id_mock = AsyncMock(
        return_value=IdListDataset(
            search_name="GeneByLocusTag",
            param_name="ds_gene_ids",
            dataset_id=101,
            record_type="transcript",
        )
    )
    written_mock = AsyncMock(return_value=_written(2))
    monkeypatch.setattr(gene_list_commit, "counted_id_list", id_mock)
    monkeypatch.setattr(gene_list_commit, "written_tree", written_mock)

    out = await gene_list_commit.commit_gene_list(
        ctx,
        [" PF3D7_0100100 ", "PF3D7_0200200", "PF3D7_0100100", "   "],
        label="Top ranked hits",
        description="Filtered in Python",
    )
    assert isinstance(out.return_value, dict)
    assert out.return_value["submittedCount"] == 2
    assert id_mock.await_args is not None
    assert id_mock.await_args.args == (
        "plasmodb",
        ["PF3D7_0100100", "PF3D7_0200200"],
    )
    assert id_mock.await_args.kwargs == {
        "record_type": "transcript",
        "strategy_name": "Top ranked hits",
    }
    assert written_mock.await_args is not None
    root = written_mock.await_args.args[1]
    assert root.search_name == "GeneByLocusTag"
    assert root.display_name == "Top ranked hits"
    assert len(ctx.deps.state.turn_markers.committed_gene_lists) == 1
    recorded = ctx.deps.state.turn_markers.committed_gene_lists[0]
    assert recorded.step_id == root.id
    assert (recorded.label, recorded.submitted_count, recorded.description) == (
        "Top ranked hits",
        2,
        "Filtered in Python",
    )


async def test_commit_gene_list_asks_before_replacing_existing_strategy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(
        site_id="plasmodb",
        strategy_session=_session_with_root(),
        tool_call_id="call_gl",
    )
    monkeypatch.setattr(
        "strategist.ai.single.replacing.get_stream_writer", lambda: lambda _c: None
    )
    with pytest.raises(ApprovalRequired):
        await gene_list_commit.commit_gene_list(
            ctx, ["PF3D7_0100100"], label="Replacement"
        )


async def test_commit_gene_list_combines_without_replace_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="plasmodb", strategy_session=_session_with_root())
    monkeypatch.setattr(
        gene_list_commit,
        "counted_id_list",
        AsyncMock(
            return_value=IdListDataset(
                search_name="GeneByLocusTag",
                param_name="ds_gene_ids",
                dataset_id=55,
                record_type="transcript",
            )
        ),
    )
    written_mock = AsyncMock(return_value=_written(1))
    monkeypatch.setattr(gene_list_commit, "written_tree", written_mock)

    out = await gene_list_commit.commit_gene_list(
        ctx,
        ["PF3D7_0100100"],
        label="Cohort",
        combine_with_current=CombineOp.INTERSECT,
    )
    assert isinstance(out.return_value, dict)
    assert out.return_value["submittedCount"] == 1
    assert written_mock.await_args is not None
    root = written_mock.await_args.args[1]
    assert root.operator is CombineOp.INTERSECT
    assert root.primary_input is not None
    assert root.primary_input.id == "s1"
    assert root.secondary_input is not None
    assert root.secondary_input.search_name == "GeneByLocusTag"


async def test_commit_gene_list_refuses_empty_oversize_and_missing_combine_root() -> (
    None
):
    ctx = lead_run_context(site_id="plasmodb")
    with pytest.raises(ModelRetry, match="non-empty ID"):
        await gene_list_commit.commit_gene_list(ctx, ["  "], label="Empty")
    with pytest.raises(ModelRetry, match="50,000"):
        await gene_list_commit.commit_gene_list(
            ctx, [f"G{i}" for i in range(50_001)], label="Too big"
        )
    with pytest.raises(ModelRetry, match="no current strategy"):
        await gene_list_commit.commit_gene_list(
            ctx,
            ["PF3D7_0100100"],
            label="Intersect",
            combine_with_current=CombineOp.INTERSECT,
        )


async def test_commit_gene_list_uses_group_search_on_orthomcl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="orthomcl")
    id_mock = AsyncMock(
        return_value=IdListDataset(
            search_name="GroupsByNameList",
            param_name="group_names",
            dataset_id=12,
            record_type="group",
        )
    )
    written_mock = AsyncMock(return_value=_written(1))
    monkeypatch.setattr(gene_list_commit, "counted_id_list", id_mock)
    monkeypatch.setattr(gene_list_commit, "written_tree", written_mock)

    await gene_list_commit.commit_gene_list(ctx, ["OG6_100001"], label="Groups")
    assert id_mock.await_args is not None
    assert id_mock.await_args.kwargs["record_type"] == "group"


async def test_commit_gene_list_translates_id_list_errors_to_model_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = lead_run_context(site_id="plasmodb")
    monkeypatch.setattr(
        gene_list_commit,
        "counted_id_list",
        AsyncMock(side_effect=EmptyIdListError("GeneByLocusTag")),
    )
    with pytest.raises(ModelRetry, match="GeneByLocusTag"):
        await gene_list_commit.commit_gene_list(ctx, ["BAD_ID"], label="Empty match")

    monkeypatch.setattr(
        gene_list_commit,
        "counted_id_list",
        AsyncMock(side_effect=IdListStepCountError("GeneByLocusTag", 2, 1)),
    )
    with pytest.raises(ModelRetry, match="GeneByLocusTag"):
        await gene_list_commit.commit_gene_list(
            ctx, ["PF3D7_0100100", "BAD_ID"], label="Partial match"
        )
