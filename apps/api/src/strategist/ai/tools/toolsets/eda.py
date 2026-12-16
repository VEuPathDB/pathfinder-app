"""The EDA toolset: explore a study in conversation and export a step."""

from pydantic_ai import RunContext, Tool
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets.abstract import AbstractToolset
from pydantic_ai.toolsets.function import FunctionToolset

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.eda_analysis import (
    open_study_analysis,
    preview_study_subset,
    set_study_filters,
)
from strategist.ai.tools.standalone.eda_catalog import (
    describe_study,
    search_studies,
)
from strategist.ai.tools.standalone.eda_compute import run_study_comparison
from strategist.ai.tools.standalone.eda_cut import ask_study_cut
from strategist.ai.tools.standalone.eda_statistics import (
    read_study_statistics,
    run_study_pca,
)
from strategist.ai.tools.standalone.eda_step import (
    EXPORT_DESCRIPTION,
    export_the_analysis,
)
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.ai.tools.toolsets._strategy_writes import StrategyWritesToolset
from strategist.platform.refusals import KeyedRefusalToolset
from strategist.services.gene_sets.homes import site_kind


async def offered_on_study_site(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer study discovery on sites that serve studies (non-OrthoMCL)."""
    return None if site_kind(ctx.deps.site_id) == "orthomcl" else tool_def


async def offered_with_open_study(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer sample filtering, compute, and step export once a study is open."""
    pending = ctx.deps.state.pending_durable_call
    if pending is not None and pending.tool_name == tool_def.name:
        return tool_def
    if site_kind(ctx.deps.site_id) == "orthomcl":
        return None
    domain = ctx.deps.state.domain
    if domain.eda_analysis is not None or domain.open_eda_sheet is not None:
        return tool_def
    return None


def build_toolset() -> AbstractToolset[LeadDeps]:
    toolset: FunctionToolset[LeadDeps] = FunctionToolset(
        max_retries=3,
        tools=[
            Tool(search_studies, prepare=offered_on_study_site),
            Tool(describe_study, prepare=offered_on_study_site),
            Tool(open_study_analysis, prepare=offered_on_study_site),
            Tool(set_study_filters, prepare=offered_with_open_study),
            Tool(preview_study_subset, prepare=offered_with_open_study),
            Tool(
                run_study_comparison,
                sequential=True,
                max_retries=3,
                prepare=offered_with_open_study,
            ),
            Tool(
                run_study_pca,
                sequential=True,
                max_retries=3,
                prepare=offered_with_open_study,
            ),
            Tool(read_study_statistics, prepare=offered_with_open_study),
            Tool(
                export_the_analysis,
                name="create_study_step",
                description=EXPORT_DESCRIPTION,
                prepare=offered_with_open_study,
            ),
            Tool(ask_study_cut, prepare=offered_with_open_study),
        ],
    )
    return StrategyWritesToolset(
        wrapped=KeyedRefusalToolset(wrapped=RefusalMemoryToolset(wrapped=toolset))
    )
