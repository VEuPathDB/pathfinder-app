from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect, words

SEARCH_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "compare_search_variants": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Compared",
            "search variants",
            "set of search variants",
            "sets of search variants",
            doing="Comparing",
            base="Compare",
        ),
    ),
    "count_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Counted", "a search", "search", "searches", doing="Counting", base="Count"
        ),
    ),
    "propose_readings": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Counted",
            "plans",
            "set of plans",
            "sets of plans",
            doing="Counting",
            base="Count",
        ),
    ),
    "count_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Counted",
            "a search by column",
            "search by column",
            "searches by column",
            doing="Counting",
            base="Count",
        ),
    ),
    "count_step_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Counted",
            "a step by column",
            "step by column",
            "steps by column",
            doing="Counting",
            base="Count",
        ),
    ),
    "genes_in_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Read the genes of",
            "a search",
            "search",
            "searches",
            doing="Reading the genes of",
            base="Read the genes of",
        ),
    ),
    "run_control_tests_on_step": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=words(
            "Tested",
            "a step on controls",
            "step on controls",
            "steps on controls",
            doing="Testing",
            base="Test",
        ),
    ),
}

__all__ = ["SEARCH_TOOLS"]
