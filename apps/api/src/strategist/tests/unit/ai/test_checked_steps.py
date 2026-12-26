"""Tests for structured CheckedStep output and committed gene-list provenance."""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)

from strategist.ai.graph.turn_records import CommittedGeneList
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests.unit.ai._strategy_judge import Judge, checked, judged_context


@pytest.mark.asyncio
async def test_committed_gene_lists_are_explained_to_the_judge_and_steps_hide_dataset_ids() -> (
    None
):
    session = StrategySession(site_id="piroplasmadb")
    graph = StrategyGraph(graph_id="g1", name="Top hits", site_id="piroplasmadb")
    graph.record_type = "transcript"
    signal = StrategyStepNode(
        id="d1",
        search_name="GenesWithSignalPeptide",
        display_name="Signal peptide",
        parameters={"organism": MultiPickValue(values=["P. falciparum 3D7"])},
    )
    gene_list = StrategyStepNode(
        id="gene_list_abc",
        search_name="GeneByLocusTag",
        display_name="Top 30 longest",
        parameters={"ds_gene_ids": MultiPickValue(values=["202398400"])},
    )
    root = StrategyStepNode(
        id="combine_1",
        search_name=COMBINE_SEARCH_NAME,
        operator=CombineOp.INTERSECT,
        primary_input=signal,
        secondary_input=gene_list,
    )
    graph.steps = flatten_tree(root)
    graph.recompute_roots()
    session.graph = graph
    session.sync_state = WDKSyncState(
        step_counts={"d1": 479, "gene_list_abc": 30, "combine_1": 30}
    )

    judge = Judge({"matches_the_request": True})
    ctx = judged_context(judge, session)
    ctx.deps.state.turn_markers.committed_gene_lists.append(
        CommittedGeneList(
            step_id="gene_list_abc",
            label="Top 30 longest",
            submitted_count=30,
            description="Ranked by protein length in Python",
        )
    )

    found = await checked(ctx, [])

    [prompt] = judge.prompts
    assert "Python-computed gene sets saved as strategy steps:" in prompt
    assert (
        "- gene_list_abc: Top 30 longest (30 IDs) - Ranked by protein length in Python"
        in prompt
    )
    assert [(s.label, s.kind, s.parameters, s.count_text) for s in found.steps] == [
        (
            "Signal peptide",
            "search",
            {"organism": "P. falciparum 3D7"},
            "479 genes",
        ),
        ("Top 30 longest", "gene_list", {}, "30 genes"),
        ("Combine", "combine", {}, "30 genes"),
    ]
    assert found.steps[2].input_labels == ["Signal peptide", "Top 30 longest"]
    assert found.steps[2].operator is CombineOp.INTERSECT
