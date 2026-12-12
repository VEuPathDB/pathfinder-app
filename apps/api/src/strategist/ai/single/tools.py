from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from inspect import getdoc
from typing import Annotated, Final

from assistant_core.platform.types import JSONObject
from pydantic import Field, JsonValue
from pydantic_ai import RunContext, Tool
from pydantic_ai.messages import ToolReturn
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset
from veupathdb_mcp import ToolErrorPayload

from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.lead.consult_tool import consult_tool
from strategist.ai.lead.delete_rules import leaves_no_step
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.lead_memory_tools import (
    forget_memory,
    remember,
    search_memory,
)
from strategist.ai.lead.lead_tools import (
    clear_the_strategy,
    list_gene_sets,
    save_gene_set,
)
from strategist.ai.single.account_reads import (
    ask_to_read_the_account,
    list_my_threads,
    read_gene_set,
    read_my_strategies,
    read_my_thread,
)
from strategist.ai.single.catalog_reads import catalog_reads
from strategist.ai.single.check_strategy import check_strategy
from strategist.ai.single.descriptions import (
    CLEAR_DESCRIPTION,
    CONSULT_DESCRIPTION,
    CONTROL_TEST_DESCRIPTION,
)
from strategist.ai.single.replacing import WholeWrite, ask_before_replacing
from strategist.ai.single.restores import (
    ADOPT_DESCRIPTION,
    INSERT_SAVED_DESCRIPTION,
    UNDO_DESCRIPTION,
    adopt_separating_strategy,
    insert_saved_strategy,
    offered_where_separation_exists,
    offered_where_strategy_exists,
    undo_last_change,
)
from strategist.ai.single.rows import suggest_next_steps
from strategist.ai.tools.standalone import (
    catalog,
    experiment,
    orthomcl_expressions,
    strategy,
    strategy_edits,
    strategy_graph,
)
from strategist.ai.tools.standalone._validation_helpers import (
    StepOkResponse,
    StepTreePayload,
)
from strategist.ai.tools.standalone.column_tally import count_by_column
from strategist.ai.tools.standalone.control_repeats import RepeatedControlTest
from strategist.ai.tools.standalone.control_sets import (
    build_control_set,
    list_control_sets,
    offered_where_control_set_attached,
    read_control_set,
    use_control_set,
)
from strategist.ai.tools.standalone.conversation_models import ClearStrategyResult
from strategist.ai.tools.standalone.diff_steps import diff_steps
from strategist.ai.tools.standalone.draft_tools import (
    combine_drafts,
    commit_strategy,
    probe_search,
)
from strategist.ai.tools.standalone.enrichment import run_enrichment
from strategist.ai.tools.standalone.export import export_result
from strategist.ai.tools.standalone.gene import read_genes
from strategist.ai.tools.standalone.gene_record import offered_where_genes_are_held
from strategist.ai.tools.standalone.ortholog_mapping import (
    map_orthologs,
    offered_where_orthology_transform_exists,
)
from strategist.ai.tools.standalone.orthomcl_expressions import (
    WRITE_PHYLETIC_DESCRIPTION,
    ComputedComparison,
    DescribedPattern,
    WrittenExpression,
    offered_where_the_taxonomy_is,
)
from strategist.ai.tools.standalone.record_reads import list_columns, read_records
from strategist.ai.tools.standalone.scored_comparison import compare_variants_scored
from strategist.ai.tools.standalone.separation import separation_tool
from strategist.ai.tools.standalone.strategy_graph import StrategySummaryResponse
from strategist.ai.tools.standalone.stream_parts import draft_snapshot_chunk
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.ai.tools.toolsets._strategy_writes import StrategyWritesToolset
from strategist.domain.strategy.revision import strategy_revision
from strategist.platform.refusals import KeyedRefusalToolset

_BUILD_DESCRIPTION: Final = """\
Build a strategy from one declarative tree. If you already drafted the tree \
with probe_search and combine_drafts, call commit_strategy(draft_handle=...) \
instead of rebuilding it here. Over a strategy that exists build_strategy \
replaces every step, so the researcher is asked first; to edit or remove one step, \
use update_leaf_params or delete_step.

The whole strategy is the one root argument: a step node whose combines nest their \
inputs. INTERSECT(UNION(A, B), C) is

    root={"operator": "INTERSECT",
          "primaryInput": {"operator": "UNION",
                           "primaryInput": {"searchName": "A", "parameters": {...}},
                           "secondaryInput": {"searchName": "B", "parameters": {...}}},
          "secondaryInput": {"searchName": "C", "parameters": {...}}}

Each parameter value takes the shape its statedSchema gives."""

_NEXT_STEPS_DESCRIPTION: Final = """\
Optionally store typed next-step action buttons under your reply, replacing \
prior buttons: one or two changes to this strategy when concrete edits fit, \
and optional follow-up questions (post-reply generation supplies researcher-voiced \
follow-ups automatically when omitted). Call this before writing your final \
reply; do not write reply prose in the same step as this call.

A click applies an add_step, replace_step, remove_step or change_value row exactly as \
stored, before your next turn, and code counts each add_step row joined to the current \
result, so the researcher sees what a next search does to the count before choosing it. \
An add_step row names its search, its parameters as get_search_overview names them, and \
the operator that joins it to the current result. A replace_step, remove_step or \
change_value row names the step it changes; replace_step names its search and \
parameters, change_value only the parameters it sets. Code words each change row's exact \
action beside its label; a label states no count.

A question is phrased in the researcher's own voice as a follow-up prompt they would \
send next (never an assistant question back to the user). A click sends it to \
Explore, which answers it and may offer a build.

A file or another site is not a row: the line under a changed result already offers it \
as a file and on the site. Set offer_finish to add "Finish the rest with your best \
guesses" after the changes. A reply ends on at most four rows."""


async def build_strategy(
    ctx: RunContext[LeadDeps],
    root: StepTreePayload,
    description: str | None = None,
) -> ToolReturn[JSONObject]:
    ask_before_replacing(ctx)
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    revision = None if graph is None else strategy_revision(graph.to_strategy_ast())
    out = await strategy.build_strategy(
        inner_context(ctx), root, description=description, base_revision=revision
    )
    match out.return_value:
        case Mapping() as body if (
            ctx.deps.drafts.order
            and not ctx.deps.drafts.committed
            and (
                body.get("wdkStrategyId") is not None or bool(body.get("pushedStepIds"))
            )
        ):
            ctx.deps.drafts.mark_committed()
            metadata = [*(out.metadata or ()), draft_snapshot_chunk(ctx.deps.drafts)]
            return replace(out, metadata=metadata)
        case _:
            return out


async def update_leaf_params(
    ctx: RunContext[LeadDeps], step_id: str, parameters: dict[str, JsonValue]
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.update_leaf_params(
        inner_context(ctx), step_id, parameters
    )


async def run_control_tests_on_step(
    ctx: RunContext[LeadDeps], wdk_step_id: int, control_set_id: str
) -> ToolReturn[RepeatedControlTest]:
    inner = inner_context(ctx)
    try:
        return await experiment.run_control_tests_on_step(
            inner, wdk_step_id, control_set_id
        )
    finally:
        ctx.deps.durable_deferrals.update(inner.deps.durable_deferrals)


async def delete_step(
    ctx: RunContext[LeadDeps], step_id: str
) -> ToolReturn[JSONObject]:
    session = ctx.deps.runtime.strategy_session
    graph = session.get_graph(None)
    if graph is not None and leaves_no_step(graph, session.sync_state, step_id):
        ask_before_replacing(ctx, WholeWrite.CLEAR)
    return await strategy_edits.delete_the_step(inner_context(ctx), step_id)


async def clear_strategy(ctx: RunContext[LeadDeps]) -> ToolReturn[ClearStrategyResult]:
    ask_before_replacing(ctx, WholeWrite.CLEAR)
    return await clear_the_strategy(ctx)


async def get_strategy(
    ctx: RunContext[LeadDeps],
    *,
    summary_only: bool = True,
    live: bool = False,
) -> ToolReturn[StrategySummaryResponse | ToolErrorPayload]:
    return await strategy_graph.get_strategy(
        inner_context(ctx), summary_only=summary_only, live=live
    )


async def lookup_phyletic_codes(
    ctx: RunContext[LeadDeps],
    query: str = "",
    parent_code: str | None = None,
) -> ToolReturn[JSONObject | ToolErrorPayload]:
    return await catalog.lookup_phyletic_codes(
        inner_context(ctx), query, parent_code=parent_code
    )


async def write_phyletic_expression(
    ctx: RunContext[LeadDeps],
    pattern: DescribedPattern = None,
    *,
    present_in: Annotated[
        list[str] | None,
        Field(
            description="Taxa or clade/genome codes where orthologs must be present."
        ),
    ] = None,
    absent_from: Annotated[
        list[str] | None,
        Field(description="Taxa or clade/genome codes where orthologs must be absent."),
    ] = None,
    min_genomes: Annotated[
        int | None,
        Field(ge=1, description="Minimum genomes across present_in pooled."),
    ] = None,
) -> ToolReturn[WrittenExpression | ComputedComparison]:
    return await orthomcl_expressions.write_phyletic_expression(
        inner_context(ctx),
        pattern,
        present_in=present_in,
        absent_from=absent_from,
        min_genomes=min_genomes,
    )


_DRAFT_MUTATING_TOOLS: Final[frozenset[str]] = frozenset(
    {"probe_search", "combine_drafts"}
)


def build_single_toolset() -> AbstractToolset[LeadDeps]:
    base: FunctionToolset[LeadDeps] = FunctionToolset(
        tools=[
            *catalog_reads(),
            Tool(list_columns),
            Tool(read_records),
            Tool(read_genes, prepare=offered_where_genes_are_held),
            Tool(list_gene_sets),
            Tool(ask_to_read_the_account, requires_approval=True),
            Tool(read_my_strategies),
            Tool(list_my_threads),
            Tool(read_my_thread),
            Tool(read_gene_set),
            Tool(search_memory),
            Tool(remember),
            Tool(forget_memory),
            Tool(probe_search),
            Tool(combine_drafts, sequential=True),
            Tool(diff_steps),
            Tool(commit_strategy),
            Tool(count_by_column),
            Tool(build_strategy, description=_BUILD_DESCRIPTION),
            Tool(
                update_leaf_params,
                description=getdoc(strategy_edits.update_leaf_params),
            ),
            Tool(delete_step, description=getdoc(strategy_edits.delete_the_step)),
            Tool(
                clear_strategy,
                description=CLEAR_DESCRIPTION,
                prepare=offered_where_strategy_exists,
            ),
            Tool(get_strategy, description=getdoc(strategy_graph.get_strategy)),
            Tool(save_gene_set),
            Tool(export_result),
            Tool(run_enrichment, sequential=True),
            Tool(build_control_set, prepare=offered_where_genes_are_held),
            Tool(list_control_sets, prepare=offered_where_genes_are_held),
            Tool(read_control_set, prepare=offered_where_genes_are_held),
            Tool(use_control_set, prepare=offered_where_genes_are_held),
            Tool(
                compare_variants_scored,
                prepare=offered_where_control_set_attached,
            ),
            Tool(
                run_control_tests_on_step,
                sequential=True,
                max_retries=3,
                description=CONTROL_TEST_DESCRIPTION,
                prepare=offered_where_control_set_attached,
            ),
            Tool(
                lookup_phyletic_codes,
                description=getdoc(catalog.lookup_phyletic_codes),
            ),
            Tool(
                write_phyletic_expression,
                prepare=offered_where_the_taxonomy_is,
                description=WRITE_PHYLETIC_DESCRIPTION,
            ),
            Tool(
                map_orthologs,
                prepare=offered_where_orthology_transform_exists,
            ),
            Tool(suggest_next_steps, description=_NEXT_STEPS_DESCRIPTION),
            Tool(check_strategy),
            Tool(
                undo_last_change,
                description=UNDO_DESCRIPTION,
                prepare=offered_where_strategy_exists,
            ),
            Tool(insert_saved_strategy, description=INSERT_SAVED_DESCRIPTION),
            separation_tool(prepare=offered_where_genes_are_held),
            Tool(
                adopt_separating_strategy,
                description=ADOPT_DESCRIPTION,
                prepare=offered_where_separation_exists,
            ),
            consult_tool(description=CONSULT_DESCRIPTION),
        ],
    )
    return StrategyWritesToolset(
        wrapped=KeyedRefusalToolset(
            wrapped=RefusalMemoryToolset(
                wrapped=base, reads=READ_ONLY_TOOLS - _DRAFT_MUTATING_TOOLS
            )
        )
    )
