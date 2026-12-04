from __future__ import annotations

from inspect import getdoc
from typing import Annotated, Final

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.tool_summary import count_noun, summary_chunks
from assistant_core.platform.types import JSONObject
from langgraph.config import get_stream_writer
from pydantic import Field, JsonValue
from pydantic_ai import ApprovalRequired, RunContext, Tool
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
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.lead.delete_rules import DeleteSurface
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.lead_memory_tools import remember, search_memory
from strategist.ai.lead.lead_reads import get_live_strategy_state
from strategist.ai.lead.lead_tools import export_gene_set, list_gene_sets, save_gene_set
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single.check_strategy import check_strategy
from strategist.ai.single.rows import suggest_next_steps
from strategist.ai.tools.standalone import (
    catalog,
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
from strategist.ai.tools.standalone.control_sets import (
    build_control_set,
    list_control_sets,
    read_control_set,
    read_gene_ids_from_gene_set,
    read_gene_ids_from_strategy,
    use_control_set,
)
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
from strategist.ai.tools.standalone.scored_comparison import compare_variants_scored
from strategist.ai.tools.standalone.search_reads import count_search, genes_in_search
from strategist.ai.tools.standalone.step_ids import read_step_ids
from strategist.ai.tools.standalone.step_tally import (
    count_step_by_column,
    step_columns,
)
from strategist.ai.tools.standalone.strategy_graph import StrategySummaryResponse
from strategist.ai.tools.standalone.strategy_rename import rename_strategy
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.operational_spec import OperationalSpec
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
Store the rows the researcher sees under your reply, replacing the rows shown before. \
A click on a row applies it exactly as stored, before your next turn.

Give two to four rows. An add_step row names its search, its parameters as \
get_search_overview names them, and the operator that joins it to the current result. \
A replace_step, remove_step or change_value row names the step it changes; replace_step \
names its search and parameters, change_value only the parameters it sets. An other row \
is words the researcher sends as a message. Code builds the opening words of each label \
and counts each row joined to the current result; a label states no count. Set \
offer_finish to add the last row, "Finish the rest with your best guesses"."""


def _single_context(ctx: RunContext[LeadDeps]) -> RunContext[AgentDeps]:
    inner = inner_context(ctx)
    inner.deps.agent_state.operational_spec_draft = OperationalSpec(
        goal=ctx.deps.state.user_prompt
    )
    return inner


def _replacement_question(ctx: RunContext[LeadDeps]) -> str | None:
    session = ctx.deps.runtime.strategy_session
    graph = session.get_graph(None)
    if graph is None or not graph.steps:
        return None
    root_count = built_counts(graph, session.sync_state).root_count
    held = count_noun(len(graph.steps), "step")
    counted = "" if root_count is None else f", {count_noun(root_count, 'gene')}"
    return f"Replace the current strategy ({held}{counted}) with a new one?"


def _ask_before_replacing(ctx: RunContext[LeadDeps]) -> None:
    question = _replacement_question(ctx)
    if question is None or ctx.tool_call_approved:
        return
    writer = get_stream_writer()
    for chunk in summary_chunks(ctx.tool_call_id, question):
        emit_chunk(writer, chunk)
    raise ApprovalRequired


async def build_strategy(
    ctx: RunContext[LeadDeps],
    root: StepTreePayload,
    description: str | None = None,
) -> ToolReturn[JSONObject]:
    _ask_before_replacing(ctx)
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    revision = None if graph is None else strategy_revision(graph.to_strategy_ast())
    return await strategy.build_strategy(
        _single_context(ctx), root, description=description, base_revision=revision
    )


async def replace_subtree(
    ctx: RunContext[LeadDeps], step_id: str, new_subtree: StepTreePayload
) -> ToolReturn[JSONObject]:
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    if graph is not None and step_id == graph.primary_root_id():
        _ask_before_replacing(ctx)
    return await strategy_edits.replace_subtree(
        _single_context(ctx), step_id, new_subtree
    )


async def apply_operations(
    ctx: RunContext[LeadDeps],
    base_revision: str,
    operations: Annotated[list[OperationPayload], Field(min_length=1)],
) -> ToolReturn[JSONObject]:
    return await strategy.apply_operations(
        _single_context(ctx), base_revision, operations
    )


async def update_leaf_params(
    ctx: RunContext[LeadDeps], step_id: str, parameters: dict[str, JsonValue]
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.update_leaf_params(
        _single_context(ctx), step_id, parameters
    )


async def update_combine_operator(
    ctx: RunContext[LeadDeps], step_id: str, operator: CombineOp
) -> ToolReturn[StepOkResponse | ToolErrorPayload]:
    return await strategy_edits.update_combine_operator(
        _single_context(ctx), step_id, operator
    )


async def delete_step(
    ctx: RunContext[LeadDeps], step_id: str
) -> ToolReturn[JSONObject]:
    return await strategy_edits.delete_the_step(
        _single_context(ctx), step_id, surface=DeleteSurface.SINGLE
    )


async def get_strategy(
    ctx: RunContext[LeadDeps], *, summary_only: bool = True
) -> ToolReturn[StrategySummaryResponse | ToolErrorPayload]:
    return await strategy_graph.get_strategy(
        _single_context(ctx), summary_only=summary_only
    )


async def lookup_phyletic_codes(
    ctx: RunContext[LeadDeps], query: str
) -> ToolReturn[JSONObject | ToolErrorPayload]:
    return await catalog.lookup_phyletic_codes(_single_context(ctx), query)


async def list_transforms(ctx: RunContext[LeadDeps]) -> ToolReturn[list[JSONObject]]:
    return await catalog.list_transforms(_single_context(ctx))


async def lookup_gene_records(
    ctx: RunContext[LeadDeps],
    query: str,
    organism: str | None = None,
    limit: int = 10,
) -> ToolReturn[GeneSearchResult]:
    return await gene.lookup_gene_records(
        _single_context(ctx), query, organism=organism, limit=limit
    )


async def get_ai_expression_summary(
    ctx: RunContext[LeadDeps], gene_id: str
) -> ToolReturn[GeneExpressionSummary | ToolErrorPayload]:
    return await gene.get_ai_expression_summary(_single_context(ctx), gene_id)


async def write_phyletic_expression(
    ctx: RunContext[LeadDeps], pattern: DescribedPattern
) -> ToolReturn[WrittenExpression | ComputedComparison]:
    return await orthomcl_expressions.write_phyletic_expression(
        _single_context(ctx), pattern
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
            Tool(delete_step, description=getdoc(strategy_edits.delete_step)),
            Tool(replace_subtree, description=_REPLACE_DESCRIPTION),
            Tool(get_strategy, description=getdoc(strategy_graph.get_strategy)),
            Tool(save_gene_set),
            Tool(export_gene_set),
            Tool(read_step_ids),
            Tool(build_control_set),
            Tool(list_control_sets),
            Tool(read_control_set),
            Tool(use_control_set),
            Tool(read_gene_ids_from_gene_set),
            Tool(read_gene_ids_from_strategy),
            Tool(compare_variants_scored),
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
        ],
    )
    return KeyedRefusalToolset(
        wrapped=RefusalMemoryToolset(wrapped=base, reads=READ_ONLY_TOOLS)
    )
