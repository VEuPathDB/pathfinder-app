from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    ToolDeclaration,
    ToolEffect,
    words,
)

ACCOUNT_READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "get_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "the strategy",
            "strategy",
            "strategies",
            by=(),
            doing="Reading",
            base="Read",
        ),
    ),
    "get_download_url": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a download link",
            "download link",
            "download links",
            by=("wdk_step_id", "attributes", "output_format"),
            doing="Reading",
            base="Read",
        ),
    ),
    "read_step_ids": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a step",
            "step",
            "steps",
            by=("wdk_step_id",),
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "list_gene_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed",
            "your gene sets",
            "gene set list",
            "gene set lists",
            by=(),
            doing="Listing",
            base="List",
        ),
    ),
    "read_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a gene set",
            "gene set",
            "gene sets",
            by=("gene_set_id",),
            doing="Reading",
            base="Read",
        ),
    ),
    "read_gene_ids_from_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a gene set",
            "gene set",
            "gene sets",
            by=("gene_set_id",),
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "read_gene_ids_from_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the genes of",
            "a strategy",
            "strategy",
            "strategies",
            by=("strategy_id",),
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "list_my_threads": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed",
            "your conversations",
            "conversation list",
            "conversation lists",
            by=(),
            doing="Listing",
            base="List",
        ),
    ),
    "read_my_strategies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read your strategies on",
            "a site",
            "site",
            "sites",
            by=("site_id",),
            doing="Reading your strategies on",
            base="Read your strategies on",
        ),
    ),
    "read_my_thread": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a conversation",
            "conversation",
            "conversations",
            by=("conversation_id",),
            doing="Reading",
            base="Read",
        ),
    ),
    "search_memory": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Ran",
            "a note search",
            "note search",
            "note searches",
            by=("query", "kind"),
            doing="Running",
            base="Run",
            named_by="query",
        ),
    ),
    "get_live_strategy_state": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "the strategy",
            "strategy",
            "strategies",
            by=(),
            doing="Reading",
            base="Read",
        ),
    ),
    "list_control_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Listed",
            "the control sets",
            "control set list",
            "control set lists",
            by=(),
            doing="Listing",
            base="List",
        ),
    ),
    "read_control_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read",
            "a control set",
            "control set",
            "control sets",
            by=("control_set_id",),
            doing="Reading",
            base="Read",
        ),
    ),
    "step_columns": ToolDeclaration(
        effect=ToolEffect.READS,
        words=words(
            "Read the columns of",
            "a step",
            "step",
            "steps",
            by=("wdk_step_id",),
            doing="Reading the columns of",
            base="Read the columns of",
        ),
    ),
}

__all__ = ["ACCOUNT_READ_TOOLS"]
