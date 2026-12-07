from __future__ import annotations

from typing import Final

from assistant_core.conversation.history import HISTORY_PROCESSORS
from pydantic import ValidationError
from pydantic_ai import Agent, DeferredToolRequests, RunContext, Tool
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import AbstractToolset, AgentToolset, FunctionToolset

from strategist.ai.agents._instructions import pinned_user_memories
from strategist.ai.agents.research_reads import research_reads, research_served
from strategist.ai.agents.site_map import with_site_map
from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.capabilities.read_once import ReadOnce
from strategist.ai.capabilities.site_reads import SiteReadFailures
from strategist.ai.capabilities.tool_reasons import ToolReasons
from strategist.ai.explore._explore_instructions import (
    EXPLORE_GENE_RECORD_RULE,
    EXPLORE_INSTRUCTIONS,
    EXPLORE_OFF_TOPIC_REDIRECT,
    EXPLORE_RESEARCH_READS,
)
from strategist.ai.explore.account_reads import (
    AccountLeaveToolset,
    ask_to_read_the_account,
    list_my_threads,
    read_gene_set,
    read_my_strategies,
    read_my_thread,
)
from strategist.ai.explore.explore_tools import catalog_reads, propose_readings
from strategist.ai.explore.follow_up_questions import (
    SUGGEST_QUESTIONS_DESCRIPTION,
    suggest_questions,
)
from strategist.ai.explore.shared_toolsets import build_sweep_toolset, turn_tool_sources
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.lead_memory_tools import remember, search_memory
from strategist.ai.lead.lead_pins import (
    pinned_eda_sheet,
    pinned_memory_index,
    pinned_user_prompt,
)
from strategist.ai.lead.lead_reads import get_live_strategy_state
from strategist.ai.lead.lead_tools import list_gene_sets
from strategist.ai.lead.linked_pages import pinned_linked_pages
from strategist.ai.lead.turn_budget import pinned_limit_warning
from strategist.ai.lead.turn_contract import (
    Mismatch,
    correct_once,
    correction_for,
    off_topic_essay,
)
from strategist.ai.tools.standalone.enrichment import run_enrichment
from strategist.ai.tools.standalone.export import export_result
from strategist.ai.tools.standalone.gene_record import (
    genes_are_held,
    offered_where_genes_are_held,
    read_gene_record,
)
from strategist.ai.tools.standalone.record_reads import (
    list_record_columns,
    read_search_table,
)
from strategist.ai.tools.standalone.result_table import read_result_table
from strategist.ai.tools.toolsets import eda
from strategist.ai.tools.toolsets._refusals import RefusalMemoryToolset
from strategist.platform.model_catalog import EXPLORE_MODELS
from strategist.platform.refusals import KeyedRefusalToolset, agent_capabilities

ExploreAgent = Agent[LeadDeps, str | DeferredToolRequests]

EXPLORE_MODEL: Final = EXPLORE_MODELS["openai"]["default"]


def build_explore_toolset() -> AbstractToolset[LeadDeps]:
    base: FunctionToolset[LeadDeps] = FunctionToolset(
        tools=[
            Tool(propose_readings),
            Tool(suggest_questions, description=SUGGEST_QUESTIONS_DESCRIPTION),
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
            Tool(export_result),
            Tool(read_result_table),
            Tool(run_enrichment, sequential=True),
            Tool(search_memory),
            Tool(remember),
        ],
    )
    return KeyedRefusalToolset(
        wrapped=RefusalMemoryToolset(
            wrapped=AccountLeaveToolset(wrapped=base), reads=READ_ONLY_TOOLS
        )
    )


_SHARED_TOOLS: Final = frozenset(
    {
        "search_eda_studies",
        "describe_eda_study",
        "open_eda_analysis",
        "set_eda_filters",
        "preview_eda_subset",
        "run_eda_compute",
        "run_eda_dimensionality_reduction",
        "read_eda_statistics",
        "optimize_search_parameters",
    }
)


def explore_may_call(ctx: RunContext[LeadDeps], tool_def: ToolDefinition) -> bool:
    del ctx
    return tool_def.name in _SHARED_TOOLS


def pinned_unreadable_strategy(ctx: RunContext[LeadDeps]) -> str | None:
    unreadable = ctx.deps.runtime.strategy_session.unreadable
    if unreadable is None:
        return None
    return (
        "The stored strategy of this conversation could not be read, so it is "
        f"shown as unreadable and no step of it can be read or built on: "
        f"{unreadable.reason}"
    )


def pinned_off_topic_redirect(ctx: RunContext[LeadDeps]) -> str | None:
    return EXPLORE_OFF_TOPIC_REDIRECT if ctx.deps.state.turn_markers.off_topic else None


def pinned_research_reads(ctx: RunContext[LeadDeps]) -> str:
    return research_reads(
        EXPLORE_RESEARCH_READS, served=research_served(ctx.deps.runtime.tool_sources)
    )


async def pinned_gene_record_rule(ctx: RunContext[LeadDeps]) -> str | None:
    return EXPLORE_GENE_RECORD_RULE if await genes_are_held(ctx.deps.site_id) else None


QUESTIONS_OWED: Final = (
    "This turn offered no questions. Call suggest_questions with one to three "
    "questions before the reply."
)


def explore_may_send_back(deps: LeadDeps) -> bool:
    return deps.turn_markers.off_topic or deps.owes_rows


def end_on_questions(
    ctx: RunContext[LeadDeps], output: str | DeferredToolRequests
) -> str | DeferredToolRequests:
    if isinstance(output, DeferredToolRequests):
        return output
    if ctx.deps.owes_rows:
        raise ModelRetry(QUESTIONS_OWED)
    domain = ctx.deps.state.domain
    try:
        domain.follow_ups.explore_offer(
            domain.proposed_readings(), domain.turn_markers.questions_offered
        )
    except ValidationError as exc:
        raise ModelRetry(str(exc)) from exc
    return output


def hold_the_redirect_short(
    ctx: RunContext[LeadDeps], output: str | DeferredToolRequests
) -> str | DeferredToolRequests:
    if not isinstance(output, str):
        return output
    sentence = off_topic_essay(output, off_topic=ctx.deps.state.turn_markers.off_topic)
    found = (
        []
        if sentence is None
        else [Mismatch(kind="off_topic_essay", sentence=sentence)]
    )
    mismatches = correct_once(ctx, found)
    if mismatches:
        raise ModelRetry(correction_for(mismatches))
    return output


def build_explore_agent() -> ExploreAgent:
    toolsets: list[AgentToolset[LeadDeps]] = [
        build_explore_toolset(),
        eda.build_toolset().filtered(explore_may_call),
        build_sweep_toolset().filtered(explore_may_call),
        turn_tool_sources,
    ]
    agent: ExploreAgent = Agent(
        EXPLORE_MODEL,
        output_type=[str, DeferredToolRequests],
        deps_type=LeadDeps,
        instructions=with_site_map(EXPLORE_INSTRUCTIONS),
        toolsets=toolsets,
        capabilities=agent_capabilities(
            [
                ToolReasons[LeadDeps](),
                ReadOnce[LeadDeps].of(),
                SiteReadFailures[LeadDeps](reads=READ_ONLY_TOOLS),
                *(ProcessHistory[LeadDeps](p) for p in HISTORY_PROCESSORS),
            ],
            toolsets=toolsets,
        ),
        retries=3,
        name="explore",
        defer_model_check=True,
    )
    for fn in (
        pinned_user_memories,
        pinned_memory_index,
        pinned_user_prompt,
        pinned_linked_pages,
        pinned_eda_sheet,
        pinned_research_reads,
        pinned_gene_record_rule,
        pinned_unreadable_strategy,
        pinned_off_topic_redirect,
        pinned_limit_warning,
    ):
        agent.instructions(name=fn.__name__, on_change="append")(fn)
    agent.output_validator(hold_the_redirect_short)
    agent.output_validator(end_on_questions)
    return agent
