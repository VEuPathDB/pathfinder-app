from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import (
    ToolDeclaration,
    ToolEffect,
)
from strategist.domain.work_lines import ToolWords

ACCOUNT_READ_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "get_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="the strategy",
            doing="Reading",
            base="Read",
        ),
    ),
    "read_step_ids": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read the genes of",
            one="a step",
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "list_gene_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Listed",
            one="your gene sets",
            doing="Listing",
            base="List",
        ),
    ),
    "read_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a gene set",
            doing="Reading",
            base="Read",
        ),
    ),
    "read_gene_ids_from_gene_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read the genes of",
            one="a gene set",
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "read_gene_ids_from_strategy": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read the genes of",
            one="a strategy",
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "list_my_threads": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Listed",
            one="your conversations",
            doing="Listing",
            base="List",
        ),
    ),
    "read_my_strategies": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read your strategies on",
            one="a site",
            doing="Reading your strategies on",
            base="Read your strategies on",
        ),
    ),
    "read_my_thread": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a conversation",
            doing="Reading",
            base="Read",
        ),
    ),
    "search_memory": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Ran",
            one="a note search",
            doing="Running",
            base="Run",
        ),
    ),
    "get_live_strategy_state": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="the strategy",
            doing="Reading",
            base="Read",
        ),
    ),
    "list_control_sets": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Listed",
            one="the control sets",
            doing="Listing",
            base="List",
        ),
    ),
    "read_control_set": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read",
            one="a control set",
            doing="Reading",
            base="Read",
        ),
    ),
    "step_columns": ToolDeclaration(
        effect=ToolEffect.READS,
        words=ToolWords(
            verb="Read the columns of",
            one="a step",
            doing="Reading the columns of",
            base="Read the columns of",
        ),
    ),
}

__all__ = ["ACCOUNT_READ_TOOLS"]
