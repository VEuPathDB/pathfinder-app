from __future__ import annotations

from inspect import getdoc
from typing import Annotated, Final

from assistant_core.platform.types import JSONObject
from pydantic import Field, JsonValue
from pydantic_ai import RunContext, Tool
from pydantic_ai.messages import ToolReturn
from pydantic_ai.toolsets import AbstractToolset, FunctionToolset
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp import ToolErrorPayload
from veupathdb_mcp.gene_lookup import GeneSearchResult
from veupathdb_mcp.wdk import GeneExpressionSummary

from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.explore.account_reads import (
    ask_to_read_the_account,
    list_my_threads,
    read_gene_set,
    read_my_strategies,
    read_my_thread,
)
from strategist.ai.explore.explore_tools import catalog_reads
from strategist.ai.lead.consult_tool import consult_tool
from strategist.ai.lead.delete_rules import leaves_no_step
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.lead_memory_tools import remember, search_memory
from strategist.ai.lead.lead_reads import get_live_strategy_state
from strategist.ai.lead.lead_tools import (
    clear_the_strategy,
    list_gene_sets,
    save_gene_set,
)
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
    undo_last_change,
)
from strategist.ai.single.rows import suggest_next_steps
from strategist.ai.tools.standalone import (
    catalog,
    experiment,
    gene,
    orthomcl_expressions,
    strategy,
    strategy_edits,
    strategy_graph,
)
from strategist.ai.tools.standalone._validation_helpers import (
    OperationPayload,
    StepOkResponse,
    StepTreePayload,
)
from strategist.ai.tools.standalone.column_tally import count_by_column
from strategist.ai.tools.standalone.control_repeats import RepeatedControlTest
from strategist.ai.tools.standalone.control_sets import (
    build_control_set,
    list_control_sets,
    read_control_set,
    read_gene_ids_from_gene_set,
    read_gene_ids_from_strategy,
    use_control_set,
)
from strategist.ai.tools.standalone.conversation_models import ClearStrategyResult
from strategist.ai.tools.standalone.enrichment import run_enrichment
from strategist.ai.tools.standalone.export import export_result
from strategist.ai.tools.standalone.gene_record import (
    offered_where_genes_are_held,
    read_gene_record,
)
from strategist.ai.tools.standalone.orthomcl_expressions import (
    WRITE_PHYLETIC_DESCRIPTION,
    ComputedComparison,
    DescribedPattern,
    WrittenExpression,
    offered_where_the_taxonomy_is,
)
from strategist.ai.tools.standalone.record_reads import (
    list_record_columns,
    read_search_table,
)
from strategist.ai.tools.standalone.result_table import read_result_table
from strategist.ai.tools.standalone.scored_comparison import compare_variants_scored
from strategist.ai.tools.standalone.search_reads import count_search, genes_in_search
from strategist.ai.tools.standalone.separation import separation_tool
from strategist.ai.tools.standalone.step_ids import read_step_ids
from strategist.ai.tools.standalone.step_tally import (
    count_step_by_column,
    step_columns,
)
from strategist.ai.tools.standalone.strategy_graph import StrategySummaryResponse
from strategist.ai.tools.standalone.strategy_rename import rename_strategy
from strategist.ai.tools.standalone.variant_comparison import compare_search_variants
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.ai.tools.toolsets._strategy_writes import StrategyWritesToolset
from strategist.domain.strategy.revision import strategy_revision
from strategist.platform.refusals import KeyedRefusalToolset

_BUILD_DESCRIPTION: Final = """\
Build a strategy from one declarative tree. Over a strategy that exists it replaces \
every step, so the researcher is asked first; to change a strategy, use apply_operations \
or a tool that changes one step.

The whole strategy is the one root argument: a step node whose combines nest their \
inputs. INTERSECT(UNION(A, B), C) is

    root={"operator": "INTERSECT",
          "primaryInput": {"operator": "UNION",
                           "primaryInput": {"searchName": "A", "parameters": {...}},
                           "secondaryInput": {"searchName": "B", "parameters": {...}}},
          "secondaryInput": {"searchName": "C", "parameters": {...}}}

Each parameter value takes the shape its statedSchema gives."""

_APPLY_DESCRIPTION: Final = """\
Change a strategy that exists with a batch of operations, sending only what changes.

base_revision is the revision from the most recent get_strategy. When the strategy \
changed since then, nothing is applied and you are told the current revision, so read it \
again and decide whether the edit still makes sense. Operations apply in order and land \
together; when one is refused the strategy stays as it was. A batch never removes a step \
or overwrites an input slot: delete_step removes one step and replace_subtree replaces \
one branch."""

_REPLACE_DESCRIPTION: Final = (
    f"{getdoc(strategy_edits.replace_subtree)} At the root it replaces the whole "
    "strategy, so the researcher is asked first."
)

_NEXT_STEPS_DESCRIPTION: Final = """\
Store the rows the researcher sees under your reply, replacing the rows shown before: \
one or two changes to this strategy, then one or two questions. With no strategy, offer \
questions only.

A click applies an add_step, replace_step, remove_step or change_value row exactly as \
stored, before your next turn, and code counts each add_step row joined to the current \
result, so the researcher sees what a next search does to the count before choosing it. \
An add_step row names its search, its parameters as get_search_overview names them, and \
the operator that joins it to the current result. A replace_step, remove_step or \
change_value row names the step it changes; replace_step names its search and \
parameters, change_value only the parameters it sets. Code words each change row's exact \
action beside its label; a label states no count.

A question is what a researcher would ask next about this result: why these genes, how \
it compares, what the biology says. Write it in their words. A click sends it to \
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
    return await strategy.build_strategy(
        inner_context(ctx), root, description=description, base_revision=revision
    )


async def replace_subtree(
    ctx: RunContext[LeadDeps], step_id: str, new_subtree: StepTreePayload
) -> ToolReturn[JSONObject]:
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    if graph is not None and step_id == graph.primary_root_id():
        ask_before_replacing(ctx)
    return await strategy_edits.replace_subtree(
        inner_context(ctx), step_id, new_subtree
    )


async def apply_operations(
    ctx: RunContext[LeadDeps],
    base_revision: str,
    operations: Annotated[list[OperationPayload], Field(min_length=1)],
) -> ToolReturn[JSONObject]:
    return await strategy.apply_operations(
        inner_context(ctx), base_revision, operations
    )


async def update_leaf_params(
    ctx: RunContext[LeadDeps], step_id: str, parameters: dict[str, JsonValue]
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.update_leaf_params(
        inner_context(ctx), step_id, parameters
    )


async def update_combine_operator(
    ctx: RunContext[LeadDeps], step_id: str, operator: CombineOp
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.update_combine_operator(
        inner_context(ctx), step_id, operator
    )


async def update_step_metadata(
    ctx: RunContext[LeadDeps], step_id: str, display_name: str
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.update_step_metadata(
        inner_context(ctx), step_id, display_name
    )


async def add_step_filter(
    ctx: RunContext[LeadDeps],
    step_id: str,
    filter_name: str,
    value: JsonValue,
    *,
    disabled: bool = False,
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.add_step_filter(
        inner_context(ctx), step_id, filter_name, value, disabled=disabled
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
    ctx: RunContext[LeadDeps], *, summary_only: bool = True
) -> ToolReturn[StrategySummaryResponse | ToolErrorPayload]:
    return await strategy_graph.get_strategy(
        inner_context(ctx), summary_only=summary_only
    )


async def lookup_phyletic_codes(
    ctx: RunContext[LeadDeps], query: str
) -> ToolReturn[JSONObject | ToolErrorPayload]:
    return await catalog.lookup_phyletic_codes(inner_context(ctx), query)


async def list_transforms(ctx: RunContext[LeadDeps]) -> ToolReturn[list[JSONObject]]:
    return await catalog.list_transforms(inner_context(ctx))


async def lookup_gene_records(
    ctx: RunContext[LeadDeps],
    query: str,
    organism: str | None = None,
    limit: int = 10,
) -> ToolReturn[GeneSearchResult]:
    return await gene.lookup_gene_records(
        inner_context(ctx), query, organism=organism, limit=limit
    )


async def get_ai_expression_summary(
    ctx: RunContext[LeadDeps], gene_id: str
) -> ToolReturn[GeneExpressionSummary | ToolErrorPayload]:
    return await gene.get_ai_expression_summary(inner_context(ctx), gene_id)


async def write_phyletic_expression(
    ctx: RunContext[LeadDeps], pattern: DescribedPattern
) -> ToolReturn[WrittenExpression | ComputedComparison]:
    return await orthomcl_expressions.write_phyletic_expression(
        inner_context(ctx), pattern
    )


def build_single_toolset() -> AbstractToolset[LeadDeps]:
    base: FunctionToolset[LeadDeps] = FunctionToolset(
        tools=[
            *catalog_reads(),
            Tool(list_record_columns),
            Tool(read_search_table),
            Tool(read_gene_record, prepare=offered_where_genes_are_held),
            Tool(get_live_strategy_state),
            Tool(list_gene_sets),
            Tool(ask_to_read_the_account, requires_approval=True),
            Tool(read_my_strategies),
            Tool(list_my_threads),
            Tool(read_my_thread),
            Tool(read_gene_set),
            Tool(search_memory),
            Tool(remember),
            Tool(count_search),
            Tool(genes_in_search),
            Tool(count_by_column),
            Tool(step_columns),
            Tool(count_step_by_column),
            Tool(build_strategy, description=_BUILD_DESCRIPTION),
            Tool(apply_operations, description=_APPLY_DESCRIPTION),
            Tool(
                update_leaf_params,
                description=getdoc(strategy_edits.update_leaf_params),
            ),
            Tool(
                update_combine_operator,
                description=getdoc(strategy_edits.update_combine_operator),
            ),
            Tool(delete_step, description=getdoc(strategy_edits.delete_the_step)),
            Tool(clear_strategy, description=CLEAR_DESCRIPTION),
            Tool(
                update_step_metadata,
                description=getdoc(strategy_edits.update_step_metadata),
            ),
            Tool(add_step_filter, description=getdoc(strategy_edits.add_step_filter)),
            Tool(replace_subtree, description=_REPLACE_DESCRIPTION),
            Tool(get_strategy, description=getdoc(strategy_graph.get_strategy)),
            Tool(save_gene_set),
            Tool(export_result),
            Tool(read_step_ids),
            Tool(read_result_table),
            Tool(run_enrichment, sequential=True),
            Tool(build_control_set),
            Tool(list_control_sets),
            Tool(read_control_set),
            Tool(use_control_set),
            Tool(read_gene_ids_from_gene_set),
            Tool(read_gene_ids_from_strategy),
            Tool(compare_variants_scored),
            Tool(compare_search_variants),
            Tool(
                run_control_tests_on_step,
                sequential=True,
                max_retries=3,
                description=CONTROL_TEST_DESCRIPTION,
            ),
            Tool(rename_strategy),
            Tool(
                lookup_phyletic_codes,
                description=getdoc(catalog.lookup_phyletic_codes),
            ),
            Tool(list_transforms, description=getdoc(catalog.list_transforms)),
            Tool(lookup_gene_records, description=getdoc(gene.lookup_gene_records)),
            Tool(
                get_ai_expression_summary,
                description=getdoc(gene.get_ai_expression_summary),
            ),
            Tool(
                write_phyletic_expression,
                prepare=offered_where_the_taxonomy_is,
                description=WRITE_PHYLETIC_DESCRIPTION,
            ),
            Tool(suggest_next_steps, description=_NEXT_STEPS_DESCRIPTION),
            Tool(check_strategy),
            Tool(undo_last_change, description=UNDO_DESCRIPTION),
            Tool(insert_saved_strategy, description=INSERT_SAVED_DESCRIPTION),
            separation_tool(),
            Tool(adopt_separating_strategy, description=ADOPT_DESCRIPTION),
            consult_tool(description=CONSULT_DESCRIPTION),
        ],
    )
    return StrategyWritesToolset(
        wrapped=KeyedRefusalToolset(
            wrapped=RefusalMemoryToolset(wrapped=base, reads=READ_ONLY_TOOLS)
        )
    )
