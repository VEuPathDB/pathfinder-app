"""The tool names the runtime's guards key on.

The guards are generic mechanisms: one refuses a repeated read-only call, the
other gives a search-specific hint on a 404. Which tools those are is
Strategist's vocabulary, and it lives here.
"""

from __future__ import annotations

from assistant_core.capabilities.repetition_guard import ToolRepetitionGuard

from strategist.ai.agents.tool_declarations import TOOL_EFFECTS
from strategist.ai.agents.tool_effect import ToolEffect

__all__ = [
    "DISCOVERY_CALL_CAPS",
    "READ_ONLY_TOOLS",
    "RECORD_READS",
    "build_tool_repetition_guard",
]


READ_ONLY_TOOLS: frozenset[str] = frozenset(
    name
    for name, effect in TOOL_EFFECTS.items()
    if effect in {ToolEffect.READS, ToolEffect.SEARCHES}
)


# Reads whose answer, for one set of arguments, no call of a run changes. A
# repeat of one in the same run is refused and names the call that answered it.
RECORD_READS: frozenset[str] = frozenset(
    {
        "read_gene_record",
        "lookup_gene_records",
        "get_ai_expression_summary",
    }
)


# A catalog tool answers from a fixed catalog, so a run that keeps rephrasing
# its query reads the same source again. A research tool reads a different
# slice of an open corpus with every phrasing, so its cap bounds the spend of
# one run and nothing else. Each cap is the run's budget for one tool, whatever
# the arguments.
DISCOVERY_CALL_CAPS: dict[str, int] = {
    "search_eda_studies": 6,
    "read_experiment": 6,
    "research_web_search": 12,
    "research_literature_search": 12,
    "search_for_searches": 12,
}


def build_tool_repetition_guard() -> ToolRepetitionGuard:
    """A repetition guard that watches Strategist's read-only tools. A repeat
    ``ReadOnce`` holds joins the same streak and spends no cap."""
    return ToolRepetitionGuard(
        read_only_tools=READ_ONLY_TOOLS,
        call_caps=DISCOVERY_CALL_CAPS,
    )
