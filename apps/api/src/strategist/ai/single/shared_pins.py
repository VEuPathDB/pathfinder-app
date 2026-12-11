from __future__ import annotations

from typing import Final

from pydantic_ai import Agent, DeferredToolRequests, ModelRetry, RunContext
from pydantic_ai.tools import ToolDefinition

from strategist.ai.agents.research_reads import research_reads, research_served
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.turn_contract import (
    Mismatch,
    correct_once,
    correction_for,
    off_topic_essay,
)
from strategist.ai.tools.standalone.gene_record import genes_are_held
from strategist.platform.model_catalog import EXPLORE_MODELS

ExploreAgent = Agent[LeadDeps, str | DeferredToolRequests]

EXPLORE_MODEL: Final = EXPLORE_MODELS["openai"]["default"]

EXPLORE_GENE_RECORD_RULE = (
    "## Gene records\nRead a gene with ``read_gene_record`` before you describe it."
)

EXPLORE_RESEARCH_READS = (
    "## Literature and web search\n"
    "Search the literature with ``research_literature_search`` and the web with "
    "``research_web_search``."
)

EXPLORE_OFF_TOPIC_REDIRECT = (
    "## This message is out of scope\n"
    "Answer in two sentences and call no tool. Say that Strategist researches "
    "questions about the pathogens on the VEuPathDB sites and builds search "
    "strategies there, and invite the researcher to ask in those terms."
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


def explore_may_send_back(deps: LeadDeps) -> bool:
    return deps.turn_markers.off_topic or deps.owes_rows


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


__all__ = [
    "EXPLORE_GENE_RECORD_RULE",
    "EXPLORE_MODEL",
    "EXPLORE_OFF_TOPIC_REDIRECT",
    "EXPLORE_RESEARCH_READS",
    "ExploreAgent",
    "explore_may_call",
    "explore_may_send_back",
    "hold_the_redirect_short",
    "pinned_gene_record_rule",
    "pinned_off_topic_redirect",
    "pinned_research_reads",
    "pinned_unreadable_strategy",
]
