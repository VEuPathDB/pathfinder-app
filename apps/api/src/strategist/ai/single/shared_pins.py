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
from strategist.services.gene_sets.homes import site_kind
from strategist.services.strategies.record_classes import (
    record_class_names,
    site_transforms,
)

ExploreAgent = Agent[LeadDeps, str | DeferredToolRequests]

EXPLORE_MODEL: Final = EXPLORE_MODELS["openai"]["default"]

EXPLORE_GENE_RECORD_RULE = (
    "## Gene records\nRead genes with ``read_genes`` before you describe them."
)

EXPLORE_RESEARCH_READS = (
    "## Literature and web search\n"
    "Search the literature with ``research_literature_search``, read open-access "
    "full text (such as methods, cutoffs, and tables) with ``research_read_paper`` "
    "by DOI, PMID, PMCID, or URL, and search the web with ``research_web_search``. "
    "Only open-access papers indexed in Europe PMC or served cleanly as open-access "
    "HTML have full text; if ``research_read_paper`` reports ``paywalled``, "
    "``publisher_blocked``, or ``abstract_only``, do not retry the paper with "
    "``research_web_search``; report the access limit and rely only on the abstract shown."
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


async def pinned_site_catalog_summary(ctx: RunContext[LeadDeps]) -> str | None:
    record_names = await record_class_names(ctx.deps.site_id)
    transforms = await site_transforms(ctx.deps.site_id)
    if not record_names and not transforms:
        return None
    lines = ["## Site catalog"]
    if record_names:
        records = ", ".join(
            f"{name} ({display})" for name, display in sorted(record_names.items())
        )
        lines.append(f"Record types: {records}")
    if transforms:
        items = "; ".join(
            f"{name} ({','.join(info.takes)} -> {info.returns})"
            for name, info in sorted(transforms.items())
        )
        lines.append(f"Transforms: {items}")
    return "\n".join(lines)


def pinned_conditional_tools(ctx: RunContext[LeadDeps]) -> str | None:
    hints: list[str] = []
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    if graph is not None and graph.steps:
        hints.append(
            "Revert the last edit with ``undo_last_change`` or clear the whole "
            "strategy with ``clear_strategy``."
        )
        if site_kind(ctx.deps.site_id) != "orthomcl":
            hints.append(
                "Transform genes to or filter by orthologs in other organisms "
                "with ``map_orthologs``."
            )
    if ctx.deps.state.domain.control_sets:
        hints.append(
            "Evaluate attached control sets with ``run_control_tests_on_step``, "
            "``compare_variants_scored``, or ``optimize_search_parameters``."
        )
    if ctx.deps.state.domain.separation_offers:
        hints.append("Adopt a winning separation with ``adopt_separating_strategy``.")
    if not hints:
        return None
    return "## Conditional tools\n" + "\n".join(hints)


def explore_may_send_back(deps: LeadDeps) -> bool:
    return deps.turn_markers.off_topic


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
    "pinned_conditional_tools",
    "pinned_gene_record_rule",
    "pinned_off_topic_redirect",
    "pinned_research_reads",
    "pinned_site_catalog_summary",
    "pinned_unreadable_strategy",
]
