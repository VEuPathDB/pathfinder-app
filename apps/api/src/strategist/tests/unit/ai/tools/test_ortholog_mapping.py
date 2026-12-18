"""Unit tests for map_orthologs subtree ID cloning in source_genes_with_ortholog mode."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue, StringValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
    subtree_ids,
)

from strategist.ai.tools.standalone import ortholog_mapping
from strategist.ai.tools.standalone.ortholog_mapping import map_orthologs
from strategist.ai.tools.standalone.strategy import WrittenTree
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_stated_reads
from strategist.tests._support.run_context import lead_run_context


async def test_map_orthologs_source_genes_clones_multistep_subtree_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Round-trip filtering clones source subtree IDs so flatten_tree accepts the combined AST."""
    seed_root = StrategyStepNode(
        id="d3",
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input=StrategyStepNode(
            id="d1",
            search_name="GenesWithSignalPeptide",
            parameters={
                "organism": MultiPickValue(values=["Neospora caninum Liverpool"]),
                "signalp_version": SinglePickValue(value="SignalP-6.0"),
            },
        ),
        secondary_input=StrategyStepNode(
            id="d2",
            search_name="GenesByTransmembraneDomains",
            parameters={
                "organism": MultiPickValue(values=["Neospora caninum Liverpool"]),
                "min_tm": StringValue(value="1"),
                "max_tm": StringValue(value="99"),
            },
        ),
    )

    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph("g1", "Secretome candidates", "plasmodb")
    graph.steps = flatten_tree(seed_root)
    graph.recompute_roots()
    session.add_graph(graph)

    ctx = lead_run_context(
        site_id="plasmodb", strategy_session=session, tool_call_id="call_ortho_clone"
    )
    serve_stated_reads(monkeypatch, list(recorded_searches().values()))
    monkeypatch.setattr(
        ortholog_mapping,
        "search_record_types",
        AsyncMock(return_value={"GenesByOrthologs": "transcript"}),
    )
    monkeypatch.setattr(
        ortholog_mapping,
        "catalog_search_definition",
        AsyncMock(return_value=recorded_searches()["GenesByOrthologs"]),
    )
    monkeypatch.setattr(
        ortholog_mapping,
        "organism_parameters",
        AsyncMock(
            return_value={
                "GenesWithSignalPeptide": "organism",
                "GenesByTransmembraneDomains": "organism",
            }
        ),
    )
    monkeypatch.setattr(
        ortholog_mapping, "tree_dataset_organisms", AsyncMock(return_value={})
    )

    built_trees: list[StrategyStepNode] = []

    async def _fake_written_tree(
        _ctx: object, root: StrategyStepNode, **_kw: object
    ) -> WrittenTree:
        flatten_tree(root)
        built_trees.append(root)
        return WrittenTree(
            payload={"ok": True, "wdkStrategyId": 99},
            chunks=[],
            size="9 steps, 120 genes",
            status="ok",
        )

    monkeypatch.setattr(ortholog_mapping, "written_tree", _fake_written_tree)

    out = await map_orthologs(
        ctx,
        ["Toxoplasma gondii GT1"],
        return_mode="source_genes_with_ortholog",
        syntenic_only=True,
    )
    assert out.return_value == {"ok": True, "wdkStrategyId": 99}

    root_node = built_trees[-1]
    flattened = flatten_tree(root_node)
    assert len(flattened) == 9
    assert root_node.operator == CombineOp.INTERSECT
    assert root_node.primary_input is not None
    assert set(subtree_ids(root_node.primary_input.id, flattened)) == {"d1", "d2", "d3"}

    reverse_node = root_node.secondary_input
    assert reverse_node is not None
    forward_node = reverse_node.primary_input
    assert forward_node is not None
    cloned_seed = forward_node.primary_input
    assert cloned_seed is not None
    assert cloned_seed.operator == CombineOp.INTERSECT
    cloned_ids = set(subtree_ids(cloned_seed.id, flattened))
    assert len(cloned_ids) == 3
    assert cloned_ids.isdisjoint({"d1", "d2", "d3"})
    assert cloned_seed.primary_input is not None
    assert cloned_seed.primary_input.search_name == "GenesWithSignalPeptide"
    assert cloned_seed.secondary_input is not None
    assert cloned_seed.secondary_input.search_name == "GenesByTransmembraneDomains"


def test_map_orthologs_docstring_points_to_paralog_count_for_single_copy() -> None:
    """Tool docstring notes paralog expansion and points to GenesByParalogCount."""
    doc = " ".join((map_orthologs.__doc__ or "").split())

    assert "includes paralogs" in doc
    assert "GenesByParalogCount" in doc
