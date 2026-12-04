from __future__ import annotations

from pydantic_ai import Tool

from strategist.ai.lead.lead_consult import consult_can_ask, consult_user
from strategist.ai.lead.sub_agent_tools import LeadDeps


def consult_tool(*, description: str | None = None) -> Tool[LeadDeps]:
    return Tool(
        consult_user,
        requires_approval=True,
        args_validator=consult_can_ask,
        description=description,
    )
