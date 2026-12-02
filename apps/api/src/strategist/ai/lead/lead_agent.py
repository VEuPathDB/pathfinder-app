"""The Lead agent, which owns the user-facing voice and calls the sub-agent tools.

The Lead reads the typed ledger after each call and decides the next tool. A phase is
a tool the Lead invokes, not a node in a fixed graph.
"""

from __future__ import annotations

from typing import Any

from assistant_core.capabilities.allowed_tools import AllowedTools
from assistant_core.capabilities.stable_instructions import StableInstructions
from assistant_core.conversation.history import HISTORY_PROCESSORS
from pydantic_ai import Agent, DeferredToolRequests, RunContext, Tool, ToolOutput
from pydantic_ai._output import DEFAULT_OUTPUT_TOOL_NAME
from pydantic_ai.capabilities import HandleDeferredToolCalls, ProcessHistory
from pydantic_ai.toolsets import AbstractToolset, AgentToolset, FunctionToolset

from strategist.ai.agents._instructions import (
    pinned_run_budget,
    pinned_user_memories,
)
from strategist.ai.agents.research_reads import research_reads, research_served
from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.capabilities.read_once import ReadOnce
from strategist.ai.capabilities.site_reads import SiteReadFailures
from strategist.ai.graph.runtime import one_toolset
from strategist.ai.lead._lead_instructions import (
    LEAD_GENE_RECORD_RULE,
    LEAD_INSTRUCTIONS,
    LEAD_RESEARCH_READS,
)
from strategist.ai.lead.card_contract import hold_the_contract_on_a_card
from strategist.ai.lead.edit_dispatch import edit_strategy
from strategist.ai.lead.frame_dispatch import frame_problem
from strategist.ai.lead.guarantees import machine_guarantees_pin, registered_tools
from strategist.ai.lead.intent_gate import withheld_tools_pin, withhold_by_turn_state
from strategist.ai.lead.lead_adoption import adopt_separating_strategy
from strategist.ai.lead.lead_catalog_reads import catalog_reads
from strategist.ai.lead.lead_consult import consult_can_ask, consult_user
from strategist.ai.lead.lead_memory_tools import remember, search_memory
from strategist.ai.lead.lead_pins import (
    pinned_conversation,
    pinned_eda_sheet,
    pinned_ledger_summary,
    pinned_memory_index,
    pinned_operational_spec,
    pinned_statistics,
    pinned_turn_briefing,
    pinned_user_intent,
    pinned_user_prompt,
)
from strategist.ai.lead.lead_proposal import (
    propose_changes,
)
from strategist.ai.lead.lead_reads import get_live_strategy_state, read_ledger_section
from strategist.ai.lead.lead_tools import (
    clear_strategy,
    delete_step,
    export_gene_set,
    list_gene_sets,
    save_gene_set,
)
from strategist.ai.lead.linked_pages import pinned_linked_pages
from strategist.ai.lead.retrieval_toolset import recording_retrievals
from strategist.ai.lead.sites_fold import TakeTheSitesFold
from strategist.ai.lead.sub_agent_dispatch import (
    build_strategy,
    recover_failed_steps,
)
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_contract import (
    LeadResponse,
    hold_the_turn_contract,
)
from strategist.ai.lead.verify_dispatch import verify_strategy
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
    genes_are_held,
    offered_where_genes_are_held,
    read_gene_record,
)
from strategist.ai.tools.standalone.optimization import (
    optimize_search_parameters,
    sweep_can_run,
)
from strategist.ai.tools.standalone.record_reads import (
    list_record_columns,
    read_search_table,
)
from strategist.ai.tools.standalone.scored_comparison import compare_variants_scored
from strategist.ai.tools.standalone.search_reads import count_search, genes_in_search
from strategist.ai.tools.standalone.separation import (
    separate_controls,
    separation_can_run,
)
from strategist.ai.tools.standalone.step_ids import read_step_ids
from strategist.ai.tools.standalone.step_tally import (
    count_step_by_column,
    step_columns,
)
from strategist.ai.tools.standalone.strategy_rename import rename_strategy
from strategist.ai.tools.standalone.variant_comparison import compare_search_variants
from strategist.ai.tools.toolsets import eda
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.platform.model_catalog import DEFAULT_MODEL_ID
from strategist.platform.refusals import KeyedRefusalToolset, agent_capabilities


def turn_tool_sources(ctx: RunContext[LeadDeps]) -> AbstractToolset[Any] | None:
    """The servers this turn resolved, as the tools of this run, recording what they return."""
    return recording_retrievals(one_toolset(ctx.deps.runtime.tool_sources), ctx.deps)


def pinned_research_reads(ctx: RunContext[LeadDeps]) -> str:
    return research_reads(
        LEAD_RESEARCH_READS, served=research_served(ctx.deps.runtime.tool_sources)
    )


async def pinned_gene_record_rule(ctx: RunContext[LeadDeps]) -> str | None:
    return LEAD_GENE_RECORD_RULE if await genes_are_held(ctx.deps.site_id) else None


def build_sweep_toolset() -> AbstractToolset[LeadDeps]:
    """The sweep, its schema the same whatever the strategy holds."""
    base: FunctionToolset[LeadDeps] = FunctionToolset(
        tools=[
            Tool(
                optimize_search_parameters,
                sequential=True,
                requires_approval=True,
                max_retries=3,
                args_validator=sweep_can_run,
            ),
        ],
    )
    return KeyedRefusalToolset(wrapped=RefusalMemoryToolset(wrapped=base))


def build_lead_toolset() -> AbstractToolset[LeadDeps]:
    """The Lead's own tools, each refusal held until a call runs, each record read once."""
    base: FunctionToolset[LeadDeps] = FunctionToolset(
        tools=[
            Tool(remember),
            Tool(search_memory),
            Tool(save_gene_set),
            Tool(list_gene_sets),
            Tool(read_step_ids),
            Tool(export_gene_set),
            Tool(read_ledger_section),
            Tool(read_gene_record, prepare=offered_where_genes_are_held),
            Tool(list_record_columns),
            Tool(read_search_table),
            Tool(get_live_strategy_state),
            *catalog_reads(),
            Tool(frame_problem),
            Tool(edit_strategy),
            Tool(build_strategy),
            Tool(recover_failed_steps),
            Tool(verify_strategy),
            Tool(compare_search_variants),
            Tool(count_search),
            Tool(count_by_column),
            Tool(step_columns),
            Tool(count_step_by_column),
            Tool(genes_in_search),
            Tool(build_control_set),
            Tool(list_control_sets),
            Tool(read_control_set),
            Tool(use_control_set),
            Tool(read_gene_ids_from_gene_set),
            Tool(read_gene_ids_from_strategy),
            Tool(compare_variants_scored),
            Tool(rename_strategy),
            Tool(clear_strategy, requires_approval=True),
            Tool(delete_step, requires_approval=True),
            Tool(consult_user, requires_approval=True, args_validator=consult_can_ask),
            Tool(
                propose_changes,
                requires_approval=True,
            ),
            Tool(
                separate_controls,
                sequential=True,
                requires_approval=True,
                max_retries=3,
                args_validator=separation_can_run,
            ),
            Tool(adopt_separating_strategy, requires_approval=True),
        ],
    )
    return KeyedRefusalToolset(
        wrapped=RefusalMemoryToolset(wrapped=base, reads=READ_ONLY_TOOLS)
    )


LeadAgent = Agent[LeadDeps, LeadResponse | DeferredToolRequests]

LEAD_ANSWER_TOOL = DEFAULT_OUTPUT_TOOL_NAME


LEAD_MODEL = DEFAULT_MODEL_ID


def build_lead_agent() -> LeadAgent:
    """A Lead agent for one turn.

    Each turn gets its own instance, so a per-turn model override never
    reaches another turn.
    """
    stable = StableInstructions[LeadDeps]()
    toolsets: list[AgentToolset[LeadDeps]] = [
        build_lead_toolset(),
        eda.build_toolset(),
        build_sweep_toolset(),
        turn_tool_sources,
    ]
    agent: LeadAgent = Agent(
        LEAD_MODEL,
        output_type=[
            ToolOutput(LeadResponse, name=LEAD_ANSWER_TOOL),
            DeferredToolRequests,
        ],
        deps_type=LeadDeps,
        instructions=LEAD_INSTRUCTIONS,
        toolsets=toolsets,
        capabilities=agent_capabilities(
            [
                ReadOnce[LeadDeps].of("lead"),
                AllowedTools[LeadDeps](rules=[withhold_by_turn_state]),
                stable,
                TakeTheSitesFold(),
                HandleDeferredToolCalls[LeadDeps](handler=hold_the_contract_on_a_card),
                SiteReadFailures[LeadDeps](reads=READ_ONLY_TOOLS),
                *(ProcessHistory[LeadDeps](p) for p in HISTORY_PROCESSORS),
            ],
            toolsets=toolsets,
        ),
        retries=3,
        description="The user's voice - orchestrates sub-agents via the Ledger",
        name="lead",
        defer_model_check=True,
    )
    for fn in (
        pinned_user_memories,
        pinned_memory_index,
        pinned_conversation,
        pinned_user_prompt,
        pinned_linked_pages,
        pinned_user_intent,
        pinned_operational_spec,
        pinned_eda_sheet,
        pinned_ledger_summary,
        pinned_statistics,
        pinned_run_budget,
        pinned_research_reads,
        pinned_gene_record_rule,
    ):
        agent.instructions(stable.section(fn))
    agent.instructions(machine_guarantees_pin(agent.toolsets))
    agent.instructions(
        stable.section(withheld_tools_pin(registered_tools(agent.toolsets)))
    )
    agent.instructions(stable.section(pinned_turn_briefing))
    agent.output_validator(hold_the_turn_contract)
    return agent
