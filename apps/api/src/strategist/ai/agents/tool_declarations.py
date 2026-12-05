from __future__ import annotations

from typing import Final

from strategist.ai.agents.tool_actions import ACTION_TOOLS
from strategist.ai.agents.tool_effect import ToolDeclaration, ToolEffect
from strategist.ai.agents.tool_reads import READ_TOOLS
from strategist.domain.work_lines import ToolWords

TOOL_DECLARATIONS: Final[dict[str, ToolDeclaration]] = {**READ_TOOLS, **ACTION_TOOLS}
TOOL_EFFECTS: Final[dict[str, ToolEffect]] = {
    name: declared.effect for name, declared in TOOL_DECLARATIONS.items()
}
TOOL_WORDS: Final[dict[str, ToolWords]] = {
    name: declared.words for name, declared in TOOL_DECLARATIONS.items()
}

__all__ = ["TOOL_DECLARATIONS", "TOOL_EFFECTS", "TOOL_WORDS"]
