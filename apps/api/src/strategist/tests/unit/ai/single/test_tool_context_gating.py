"""Static per-site tool surface and runtime prerequisite tests for the single agent."""

from __future__ import annotations

import pytest
from assistant_core.capabilities.refused_calls import CallRefused
from pydantic_ai import ModelRetry, ToolDefinition
from pydantic_ai.toolsets import CombinedToolset
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.restores import (
    NO_EARLIER_REVISION,
    adopt_separating_strategy,
    undo_last_change,
)
from strategist.ai.single.shared_pins import pinned_site_catalog_summary
from strategist.ai.single.tools import build_single_toolset, clear_strategy
from strategist.ai.tools.standalone import gene_record, orthomcl_expressions
from strategist.ai.tools.standalone._eda_open import NO_STUDY_OPEN
from strategist.ai.tools.toolsets import eda
from strategist.domain.eda_parts import OpenEdaSheet
from strategist.domain.evidence import NamedControlSet
from strategist.domain.strategy.record_class_check import SearchRecordClasses
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.separation import recorded_offer

_SET_ID = "96eaafb0-659c-4041-8bf3-5c66e5a9f95c"

_EDA_OPEN_TOOLS = {
    "read_study_filter_sheet",
    "set_study_filters",
    "preview_study_subset",
    "run_study_comparison",
    "run_study_pca",
    "export_study_subset",
    "ask_study_cut",
}
_EDA_DISCOVERY_TOOLS = {
    "search_studies",
    "describe_study",
    "open_study_analysis",
}
_CONTROL_DEPENDENT_TOOLS = {
    "compare_variants_scored",
    "run_control_tests_on_step",
    "optimize_search_parameters",
}
_GENE_SITE_TOOLS = {
    "read_genes",
    "build_control_set",
    "list_control_sets",
    "read_control_set",
    "use_control_set",
    "separate_controls",
}
_POST_STRATEGY_TOOLS = {"clear_strategy", "undo_last_change"}


def _patch_site_metadata(monkeypatch: pytest.MonkeyPatch, *, site_id: str) -> None:
    if site_id == "orthomcl":
        record_names = {"group": "Ortholog Groups", "sequence": "Sequences"}
        transforms = {
            "GroupsByText": SearchRecordClasses(
                display_name="Text", returns="group", takes=("sequence",)
            )
        }
        serves_ortho = True
    else:
        record_names = {"transcript": "Genes", "organism": "Organisms"}
        transforms = {
            "GenesByOrthologs": SearchRecordClasses(
                display_name="Orthologs",
                returns="transcript",
                takes=("transcript",),
            )
        }
        serves_ortho = False

    async def _names(_site: str) -> dict[str, str]:
        return record_names

    async def _transforms(_site: str) -> dict[str, SearchRecordClasses]:
        return transforms

    async def _serves_ortho(_site: str) -> bool:
        return serves_ortho

    monkeypatch.setattr(gene_record, "record_class_names", _names)
    monkeypatch.setattr("strategist.ai.single.shared_pins.record_class_names", _names)
    monkeypatch.setattr("strategist.ai.single.shared_pins.site_transforms", _transforms)
    monkeypatch.setattr(orthomcl_expressions, "serves_ortho_taxonomy", _serves_ortho)


async def _offered_names(deps: LeadDeps) -> dict[str, ToolDefinition]:
    agent = build_single_agent()
    ctx = lead_run_context(site_id=deps.site_id, strategy_session=deps.strategy_session)
    ctx = type(ctx)(
        deps=deps,
        model=ctx.model,
        usage=ctx.usage,
        usage_limits=ctx.usage_limits,
    )
    combined = CombinedToolset([build_single_toolset(), eda.build_toolset()])
    user_tools = await combined.get_tools(ctx)
    # Also resolve dynamic toolsets registered directly on the single agent.
    extra: dict[str, ToolDefinition] = {}
    for toolset in agent.toolsets:
        resolved = await toolset.get_tools(ctx)
        for name, tool in resolved.items():
            extra[name] = tool.tool_def
    for name, tool in user_tools.items():
        extra[name] = tool.tool_def
    return extra


async def test_plasmodb_tool_definitions_stay_identical_across_state_transitions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_site_metadata(monkeypatch, site_id="plasmodb")
    before_ctx = lead_run_context(site_id="plasmodb")
    before = await _offered_names(before_ctx.deps)
    before_names = set(before)

    assert before_names >= _GENE_SITE_TOOLS
    assert before_names >= _EDA_DISCOVERY_TOOLS
    assert before_names >= _EDA_OPEN_TOOLS
    assert before_names >= _POST_STRATEGY_TOOLS
    assert before_names >= _CONTROL_DEPENDENT_TOOLS
    assert "adopt_separating_strategy" in before_names
    assert "write_phyletic_expression" not in before_names

    session = StrategySession(site_id="plasmodb")
    graph = StrategyGraph("g1", "g", "plasmodb")
    graph.steps = flatten_tree(StrategyStepNode(id="s1", search_name="GenesByText"))
    graph.recompute_roots()
    session.add_graph(graph)

    after_ctx = lead_run_context(site_id="plasmodb", strategy_session=session)
    after_ctx.deps.state.domain.attach_control_set(
        NamedControlSet(id=_SET_ID, name="Signal peptides")
    )
    after_ctx.deps.state.domain.open_eda_sheet = OpenEdaSheet(dataset_id="DS_study")
    offer = recorded_offer()
    after_ctx.deps.state.domain.separation_offers[offer.task_id] = offer

    after = await _offered_names(after_ctx.deps)

    assert set(after) == before_names
    for name in before_names:
        assert after[name].parameters_json_schema == before[name].parameters_json_schema
        assert after[name].description == before[name].description


async def test_orthomcl_offers_phyletic_writer_and_hides_gene_and_eda_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_site_metadata(monkeypatch, site_id="orthomcl")
    ctx = lead_run_context(site_id="orthomcl")

    names = set(await _offered_names(ctx.deps))

    assert "write_phyletic_expression" in names
    assert _GENE_SITE_TOOLS.isdisjoint(names)
    assert _EDA_DISCOVERY_TOOLS.isdisjoint(names)
    assert _EDA_OPEN_TOOLS.isdisjoint(names)
    assert _CONTROL_DEPENDENT_TOOLS.isdisjoint(names)


async def test_pinned_site_catalog_summary_lists_records_and_transforms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_site_metadata(monkeypatch, site_id="plasmodb")
    ctx = lead_run_context(site_id="plasmodb")

    catalog_text = await pinned_site_catalog_summary(ctx)
    assert catalog_text is not None
    assert "transcript (Genes)" in catalog_text
    assert "GenesByOrthologs (transcript -> transcript)" in catalog_text


async def test_handlers_refuse_missing_prerequisites_with_model_retry() -> None:
    ctx = lead_run_context(site_id="plasmodb")

    with pytest.raises(ModelRetry, match=r"There is no strategy to clear\."):
        await clear_strategy(ctx)

    with pytest.raises(CallRefused, match=NO_EARLIER_REVISION):
        await undo_last_change(ctx)

    with pytest.raises(ModelRetry, match="missing-task"):
        await adopt_separating_strategy(ctx, "missing-task")

    with pytest.raises(ModelRetry, match=NO_STUDY_OPEN):
        eda._require_open_study(ctx)

    with pytest.raises(ModelRetry, match=NO_STUDY_OPEN):
        await eda._pca_study_is_open(ctx)
