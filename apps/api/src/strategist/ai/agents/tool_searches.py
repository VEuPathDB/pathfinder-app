from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.domain.work_lines import ToolWords

SEARCH_TOOLS: Final[dict[str, ToolDeclaration]] = {
    "probe_search": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Checked",
            one="searches",
            doing="Checking",
            base="Check",
        ),
    ),
    "combine_drafts": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Combined",
            one="steps",
            doing="Combining",
            base="Combine",
            named_by="label",
        ),
    ),
    "diff_steps": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Compared",
            one="gene sets",
            doing="Comparing",
            base="Compare",
        ),
    ),
    "count_by_column": ToolDeclaration(
        effect=ToolEffect.SEARCHES,
        words=ToolWords(
            verb="Counted",
            one="records by column",
            doing="Counting",
            base="Count",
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
