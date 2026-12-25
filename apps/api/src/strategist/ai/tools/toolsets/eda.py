"""The EDA toolset: explore a study in conversation and export a step."""

from pydantic_ai import ModelRetry, RunContext, Tool
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets.abstract import AbstractToolset
from pydantic_ai.toolsets.function import FunctionToolset

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._eda_open import NO_STUDY_OPEN
from strategist.ai.tools.standalone.eda_analysis import (
    open_study_analysis,
    preview_study_subset,
    read_study_filter_sheet,
    set_study_filters,
)
from strategist.ai.tools.standalone.eda_catalog import (
    describe_study,
    search_studies,
)
from strategist.ai.tools.standalone.eda_compute import (
    EdaVariableSpecIn,
    GroupBLabels,
    run_study_comparison,
)
from strategist.ai.tools.standalone.eda_cut import ask_study_cut
from strategist.ai.tools.standalone.eda_statistics import run_study_pca
from strategist.ai.tools.standalone.eda_step import (
    EXPORT_DE_DESCRIPTION,
    EXPORT_SUBSET_DESCRIPTION,
    export_de_genes,
    export_study_subset,
)
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.ai.tools.toolsets._strategy_writes import StrategyWritesToolset
from strategist.platform.refusals import KeyedRefusalToolset
from strategist.services.gene_sets.homes import site_kind


async def offered_on_study_site(
    ctx: RunContext[LeadDeps], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """Offer study tools on sites that serve studies (non-OrthoMCL)."""
    return None if site_kind(ctx.deps.site_id) == "orthomcl" else tool_def


def _require_open_study(ctx: RunContext[LeadDeps]) -> None:
    """Refuse durable study jobs before deferring when no study is open."""
    domain = ctx.deps.state.domain
    if domain.eda_analysis is None and domain.open_eda_sheet is None:
        raise ModelRetry(NO_STUDY_OPEN)


async def _comparison_study_is_open(
    ctx: RunContext[LeadDeps],
    *,
    comparator_variable: EdaVariableSpecIn,
    group_a_labels: list[str],
    group_b_labels: GroupBLabels,
    value_variable_id: str | None = None,
    caption: str = "",
) -> None:
    del comparator_variable, group_a_labels, group_b_labels
    del value_variable_id, caption
    _require_open_study(ctx)


async def _pca_study_is_open(
    ctx: RunContext[LeadDeps],
    *,
    color_by_variable: EdaVariableSpecIn | None = None,
    value_variable_id: str | None = None,
    caption: str = "",
) -> None:
    del color_by_variable, value_variable_id, caption
    _require_open_study(ctx)


def build_toolset() -> AbstractToolset[LeadDeps]:
    toolset: FunctionToolset[LeadDeps] = FunctionToolset(
        max_retries=3,
        tools=[
            Tool(search_studies, prepare=offered_on_study_site),
            Tool(describe_study, prepare=offered_on_study_site),
            Tool(open_study_analysis, prepare=offered_on_study_site),
            Tool(read_study_filter_sheet, prepare=offered_on_study_site),
            Tool(set_study_filters, prepare=offered_on_study_site),
            Tool(preview_study_subset, prepare=offered_on_study_site),
            Tool(
                run_study_comparison,
                sequential=True,
                max_retries=3,
                args_validator=_comparison_study_is_open,
                prepare=offered_on_study_site,
            ),
            Tool(
                run_study_pca,
                sequential=True,
                max_retries=3,
                args_validator=_pca_study_is_open,
                prepare=offered_on_study_site,
            ),
            Tool(
                export_study_subset,
                description=EXPORT_SUBSET_DESCRIPTION,
                prepare=offered_on_study_site,
            ),
            Tool(
                export_de_genes,
                description=EXPORT_DE_DESCRIPTION,
                prepare=offered_on_study_site,
            ),
            Tool(ask_study_cut, prepare=offered_on_study_site),
        ],
    )
    return StrategyWritesToolset(
        wrapped=KeyedRefusalToolset(wrapped=RefusalMemoryToolset(wrapped=toolset))
    )
