from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Final

from strategist.ai.agents.tool_account_reads import ACCOUNT_READ_TOOLS
from strategist.ai.agents.tool_actions import ACTION_TOOLS
from strategist.ai.agents.tool_audit_reads import AUDIT_READ_TOOLS
from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.ai.agents.tool_reads import READ_TOOLS
from strategist.ai.agents.tool_searches import SEARCH_TOOLS
from strategist.domain.owner_reads import OWNER_READ_TOOLS
from strategist.domain.work_lines import ToolWords


def joined(*tables: Mapping[str, ToolDeclaration]) -> dict[str, ToolDeclaration]:
    names = Counter(name for table in tables for name in table)
    twice = sorted(name for name, seen in names.items() if seen > 1)
    if twice:
        msg = f"Declared twice: {', '.join(twice)}"
        raise ValueError(msg)
    named = sorted(
        name
        for table in tables
        for name, declared in table.items()
        if name in OWNER_READ_TOOLS and declared.words.named_by is not None
    )
    if named:
        msg = f"{', '.join(named)} names nothing: it reads the owner's account"
        raise ValueError(msg)
    return {name: declared for table in tables for name, declared in table.items()}


TOOL_DECLARATIONS: Final[dict[str, ToolDeclaration]] = joined(
    READ_TOOLS, ACCOUNT_READ_TOOLS, AUDIT_READ_TOOLS, SEARCH_TOOLS, ACTION_TOOLS
)
TOOL_EFFECTS: Final[dict[str, ToolEffect]] = {
    name: declared.effect for name, declared in TOOL_DECLARATIONS.items()
}
TOOL_WORDS: Final[dict[str, ToolWords]] = {
    name: declared.words for name, declared in TOOL_DECLARATIONS.items()
}

__all__ = ["TOOL_DECLARATIONS", "TOOL_EFFECTS", "TOOL_WORDS", "joined"]
