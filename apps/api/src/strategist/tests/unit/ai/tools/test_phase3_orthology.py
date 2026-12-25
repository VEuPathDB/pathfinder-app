"""Unit tests for Phase 3 phyletic browsing, expression shorthand, and map_orthologs."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic_ai import ModelRetry, Tool, ToolDefinition
from veupathdb.domain.parameters import (
    MultiPickValue,
    PhyleticNode,
    PhyleticTree,
    SinglePickValue,
    StringValue,
)
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb.wdk import (
    StrategyAPI,
    VEuPathDBClient,
    WDKAnswer,
    WDKRecordType,
)
from veupathdb_mcp import catalog as mcp_catalog
from veupathdb_mcp.catalog import (
    AllOf,
    CountTerm,
    PhyleticExpressionResult,
    PhyleticPattern,
    PhyleticSelectionSummary,
)

from strategist.ai.single import tools
from strategist.ai.tools.standalone import (
    catalog as catalog_tool,
)
from strategist.ai.tools.standalone import (
    ortholog_mapping,
    orthomcl_expressions,
)
from strategist.ai.tools.standalone.ortholog_mapping import (
    map_orthologs,
    offered_where_orthology_transform_exists,
)
from strategist.ai.tools.standalone.orthomcl_expressions import (
    WRITE_PHYLETIC_DESCRIPTION,
    WrittenExpression,
)
from strategist.ai.tools.standalone.strategy import WrittenTree
from strategist.domain.strategy.record_class_check import SearchRecordClasses
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.experiment import draft_probe
from strategist.services.experiment.variant_comparison import VariantSpec
from strategist.tests._support.phyletic_search import PHYLETIC_SEARCH
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_stated_reads
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.synthetic_taxonomy import synthetic_tree
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import agent_run_context, summary_of


def _small_phyletic_tree() -> PhyleticTree:
    return PhyleticTree(
        roots=[
            PhyleticNode(
                code="MAMM",
                label="Mammalia",
                depth=1,
                clade=True,
                children=[
                    PhyleticNode(
                        code="hsap",
                        label="Homo sapiens REF",
                        depth=2,
                        clade=False,
                    ),
                    PhyleticNode(
                        code="mmus",
                        label="Mus musculus",
                        depth=2,
                        clade=False,
                    ),
                ],
            ),
            PhyleticNode(
                code="pfal",
                label="Plasmodium falciparum 3D7",
                depth=1,
                clade=False,
            ),
        ]
    )


async def test_lookup_phyletic_codes_forwards_parent_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, str, str, str | None]] = []

    async def _record_types(_site: str, _names: list[str]) -> dict[str, str]:
        return {"GenesByOrthologPattern": "transcript"}

    async def _fake_lookup(
        site_id: str,
        record_type: str,
        query: str = "",
        *,
        parent_code: str | None = None,
    ) -> dict[str, Any]:
        calls.append((site_id, record_type, query, parent_code))
        return {
            "query": query,
            "matches": [
                {"code": "PLAS", "label": "Plasmodium", "leaf": False, "genomes": 25}
            ],
            "species": [],
            "total": 1,
            "hint": "Use clade code",
        }

    monkeypatch.setattr(catalog_tool, "search_record_types", _record_types)
    monkeypatch.setattr(mcp_catalog, "lookup_phyletic_codes", _fake_lookup)

    ctx = agent_run_context(site_id="plasmodb")
    out = await catalog_tool.lookup_phyletic_codes(ctx, query="", parent_code="APIC")

    assert calls == [("plasmodb", "transcript", "", "APIC")]
    summary = summary_of(out)
    assert summary is not None
    assert summary.data["action"] == "Browsed phyletic clade APIC"
    assert summary.data["result"] == "1 code"


async def test_probe_attaches_phyletic_resolution_for_ortholog_pattern(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record_type = WDKRecordType.model_validate(
        {
            "urlSegment": "transcript",
            "fullName": "transcript.transcript",
            "displayName": "Transcript",
            "displayNamePlural": "Transcripts",
            "shortDisplayName": "Transcript",
            "description": "",
            "recordIdAttributeName": "primary_key",
            "primaryKeyColumnRefs": ["source_id", "project_id"],
            "attributes": [
                {
                    "name": "gene_product",
                    "displayName": "Product",
                    "columnDataType": "STRING",
                    "tools": {"reports": []},
                }
            ],
        }
    )
    api = Mock(spec=StrategyAPI)
    api.get_record_type_info = AsyncMock(return_value=record_type)
    client = Mock(spec=VEuPathDBClient)
    client.run_search_report = AsyncMock(
        return_value=WDKAnswer.model_validate(
            {
                "meta": {"totalCount": 0, "responseCount": 0},
                "records": [],
            }
        )
    )
    monkeypatch.setattr(draft_probe, "get_strategy_api", lambda _s: api)
    monkeypatch.setattr(draft_probe, "get_wdk_client", lambda _s: client)
    monkeypatch.setattr(
        draft_probe,
        "catalog_search_definition",
        AsyncMock(return_value=recorded_searches()["GenesByOrthologPattern"]),
    )
    monkeypatch.setattr(
        draft_probe,
        "phyletic_tree_for_search",
        AsyncMock(return_value=_small_phyletic_tree()),
    )

    spec = VariantSpec(
        label="Conserved in mammals",
        search_name="GenesByOrthologPattern",
        record_type="transcript",
        parameters={
            "included_species": StringValue(value="MAMM"),
            "excluded_species": StringValue(value="pfal"),
        },
    )
    probed = await draft_probe.probe_search_answer("plasmodb", spec)
    assert isinstance(probed.phyletic_resolution, PhyleticSelectionSummary)
    assert probed.phyletic_resolution.included_codes == ["MAMM"]
    assert probed.phyletic_resolution.excluded_codes == ["pfal"]
    assert probed.phyletic_resolution.included_genome_count == 2
    assert probed.phyletic_resolution.excluded_genome_count == 1
    assert probed.phyletic_resolution.warnings == []

    other_spec = VariantSpec(
        label="Text",
        search_name="GenesByText",
        record_type="transcript",
        parameters={"text_expression": StringValue(value="kinase")},
    )
    other = await draft_probe.probe_search_answer("plasmodb", other_spec)
    assert other.phyletic_resolution is None


async def test_write_phyletic_expression_budget_shorthand_and_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tool_def = Tool(
        tools.write_phyletic_expression, description=WRITE_PHYLETIC_DESCRIPTION
    ).tool_def
    total_chars = len(tool_def.description or "") + len(
        json.dumps(tool_def.parameters_json_schema)
    )
    assert total_chars <= 3_500

    seen_patterns: list[PhyleticPattern] = []

    async def _fake_tree(_site: str) -> PhyleticTree:
        return synthetic_tree()

    async def _fake_write(
        _site: str, written: PhyleticPattern
    ) -> PhyleticExpressionResult:
        seen_patterns.append(written)
        return PhyleticExpressionResult(
            site_id="orthomcl",
            expression="FERN>=1 AND MOSS>=1",
            reading="present in fern and moss",
            groups=12,
            codes=("FERN", "MOSS"),
            maximum_reads=0,
        )

    monkeypatch.setattr(orthomcl_expressions, "ortho_taxonomy", _fake_tree)
    monkeypatch.setattr(orthomcl_expressions, "answer_phyletic_pattern", _fake_write)
    serve_stated_reads(monkeypatch, [*recorded_searches().values(), PHYLETIC_SEARCH])

    ctx = lead_run_context(site_id="orthomcl")
    out = await tools.write_phyletic_expression(
        ctx, present_in=["FERN", "MOSS"], absent_from=["lna"]
    )
    written = returned(out, WrittenExpression)
    assert written.groups == 12
    assert isinstance(seen_patterns[-1], AllOf)
    assert len(seen_patterns[-1].terms) == 3

    await tools.write_phyletic_expression(
        ctx, present_in=["FERN", "MOSS"], min_genomes=2
    )
    assert isinstance(seen_patterns[-1], CountTerm)

    await tools.write_phyletic_expression(
        ctx,
        pattern={
            "kind": "count",
            "of": {"kind": "codes", "codes": ["FERN"]},
            "measure": "genomes",
            "condition": "at_least",
            "value": 1,
        },
    )
    assert isinstance(seen_patterns[-1], CountTerm)

    with pytest.raises(ModelRetry, match="not both"):
        await tools.write_phyletic_expression(
            ctx,
            pattern={
                "kind": "count",
                "of": {"kind": "codes", "codes": ["FERN"]},
                "condition": "absent",
            },
            present_in=["MOSS"],
        )

    with pytest.raises(ModelRetry, match="Pass pattern, present_in, or absent_from"):
        await tools.write_phyletic_expression(ctx)

    with pytest.raises(ModelRetry, match="min_genomes requires present_in"):
        await tools.write_phyletic_expression(ctx, min_genomes=2)

    with pytest.raises(ModelRetry, match="Invalid phyletic pattern"):
        await tools.write_phyletic_expression(ctx, pattern={"kind": "bogus"})


async def test_map_orthologs_gating_and_modes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _plasmo_transforms(_site: str) -> dict[str, SearchRecordClasses]:
        return {
            "GenesByOrthologs": SearchRecordClasses(
                display_name="Transform by Orthology",
                returns="transcript",
                takes=("transcript",),
            )
        }

    async def _ortho_transforms(_site: str) -> dict[str, SearchRecordClasses]:
        return {}

    tool_def = ToolDefinition(name="map_orthologs", description="Map orthologs")

    empty_ctx = lead_run_context(site_id="plasmodb")
    monkeypatch.setattr(ortholog_mapping, "site_transforms", _plasmo_transforms)
    assert (
        await offered_where_orthology_transform_exists(empty_ctx, tool_def) is tool_def
    )

    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph("g1", "PFal kinases", "plasmodb")
    graph.steps = flatten_tree(
        StrategyStepNode(
            id="step_1",
            search_name="GenesByTaxon",
            parameters={
                "organism": MultiPickValue(values=["Neospora caninum Liverpool"])
            },
        )
    )
    graph.recompute_roots()
    session.add_graph(graph)

    ctx = lead_run_context(
        site_id="plasmodb", strategy_session=session, tool_call_id="call_ortho"
    )
    assert await offered_where_orthology_transform_exists(ctx, tool_def) is tool_def

    monkeypatch.setattr(ortholog_mapping, "site_transforms", _ortho_transforms)
    assert await offered_where_orthology_transform_exists(ctx, tool_def) is None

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

    built_trees: list[StrategyStepNode] = []

    async def _fake_written_tree(
        _ctx: object, root: StrategyStepNode, **_kw: object
    ) -> WrittenTree:
        built_trees.append(root)
        return WrittenTree(
            payload={"ok": True, "wdkStrategyId": 77},
            chunks=[],
            size="2 steps, 45 genes",
            status="ok",
        )

    monkeypatch.setattr(ortholog_mapping, "written_tree", _fake_written_tree)

    out_target = await map_orthologs(ctx, ["Toxoplasma gondii GT1"], syntenic_only=True)
    assert out_target.return_value == {"ok": True, "wdkStrategyId": 77}
    assert built_trees[-1].search_name == "GenesByOrthologs"
    assert built_trees[-1].primary_input is not None
    assert built_trees[-1].primary_input.id == "step_1"
    assert built_trees[-1].parameters["organism"] == MultiPickValue(
        values=["Toxoplasma gondii GT1"]
    )
    assert built_trees[-1].parameters["isSyntenic"] == SinglePickValue(value="yes")

    monkeypatch.setattr(
        ortholog_mapping,
        "organism_parameters",
        AsyncMock(return_value={"GenesByTaxon": "organism"}),
    )
    monkeypatch.setattr(
        ortholog_mapping, "tree_dataset_organisms", AsyncMock(return_value={})
    )
    out_roundtrip = await map_orthologs(
        ctx,
        ["Toxoplasma gondii GT1"],
        return_mode="source_genes_with_ortholog",
    )
    assert out_roundtrip.return_value == {"ok": True, "wdkStrategyId": 77}
    root_node = built_trees[-1]
    assert root_node.operator == CombineOp.INTERSECT
    assert root_node.primary_input is not None
    assert root_node.primary_input.id == "step_1"
    rev = root_node.secondary_input
    assert rev is not None
    assert rev.search_name == "GenesByOrthologs"
    assert rev.parameters["organism"] == MultiPickValue(
        values=["Neospora caninum Liverpool"]
    )
    fwd = rev.primary_input
    assert fwd is not None
    assert fwd.search_name == "GenesByOrthologs"
    assert fwd.parameters["organism"] == MultiPickValue(
        values=["Toxoplasma gondii GT1"]
    )
    assert fwd.primary_input is not None
    assert fwd.primary_input.id != "step_1"
    assert len(flatten_tree(root_node)) == 5

    with pytest.raises(ModelRetry, match="not a step of this strategy"):
        await map_orthologs(ctx, ["Toxoplasma gondii GT1"], step_id="ghost")
