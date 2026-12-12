"""The EDA toolset: explore a study in conversation and export a step."""

from pydantic_ai import RunContext, Tool
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets.abstract import AbstractToolset
from pydantic_ai.toolsets.function import FunctionToolset

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone.eda_analysis import (
    open_eda_analysis,
    preview_eda_subset,
    set_eda_filters,
)
from strategist.ai.tools.standalone.eda_catalog import (
    describe_eda_study,
    search_eda_studies,
)
from strategist.ai.tools.standalone.eda_compute import run_eda_compute
from strategist.ai.tools.standalone.eda_cut import ask_eda_cut
from strategist.ai.tools.standalone.eda_statistics import (
    read_eda_statistics,
    run_eda_dimensionality_reduction,
)
from strategist.ai.tools.standalone.eda_step import (
    EXPORT_DESCRIPTION,
    export_the_analysis,
)
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.ai.tools.toolsets._strategy_writes import StrategyWritesToolset
from strategist.platform.refusals import KeyedRefusalToolset
from strategist.services.gene_sets.homes import site_kind


async def offered_on_eda_site(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer study discovery on sites that serve EDA studies (non-OrthoMCL)."""
    return None if site_kind(ctx.deps.site_id) == "orthomcl" else tool_def


async def offered_with_open_eda(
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
            Tool(search_eda_studies, prepare=offered_on_eda_site),
            Tool(describe_eda_study, prepare=offered_on_eda_site),
            Tool(open_eda_analysis, prepare=offered_on_eda_site),
            Tool(set_eda_filters, prepare=offered_with_open_eda),
            Tool(preview_eda_subset, prepare=offered_with_open_eda),
            Tool(
                run_eda_compute,
                sequential=True,
                max_retries=3,
                prepare=offered_with_open_eda,
            ),
            Tool(
                run_eda_dimensionality_reduction,
                sequential=True,
                max_retries=3,
                prepare=offered_with_open_eda,
            ),
            Tool(read_eda_statistics, prepare=offered_with_open_eda),
            Tool(
                export_the_analysis,
                name="create_eda_step",
                description=EXPORT_DESCRIPTION,
                prepare=offered_with_open_eda,
            ),
            Tool(ask_eda_cut, prepare=offered_with_open_eda),
        ],
    )
    return StrategyWritesToolset(
        wrapped=KeyedRefusalToolset(wrapped=RefusalMemoryToolset(wrapped=toolset))
    )
