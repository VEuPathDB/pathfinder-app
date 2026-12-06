from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.domain.work_lines import ToolWords

SEARCH_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "compare_search_variants": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Compared",
            one="search variants",
            doing="Comparing",
            base="Compare",
        ),
    ),
    "count_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(verb="Counted", one="a search", doing="Counting", base="Count"),
    ),
    "propose_readings": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Counted",
            one="plans",
            doing="Counting",
            base="Count",
        ),
    ),
    "count_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Counted",
            one="a search by column",
            doing="Counting",
            base="Count",
        ),
    ),
    "count_step_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Counted",
            one="a step by column",
            doing="Counting",
            base="Count",
        ),
    ),
    "genes_in_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Read the genes of",
            one="a search",
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "run_control_tests_on_step": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Tested",
            one="a step on controls",
            doing="Testing",
            base="Test",
        ),
    ),
    "run_enrichment": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Ran",
            one="an enrichment",
            doing="Running",
            base="Run",
        ),
    ),
}

__all__ = ["SEARCH_TOOLS"]
