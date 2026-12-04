from __future__ import annotations

from pydantic_ai import Tool

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.lead_consult import consult_user


def consult_tool(*, description: str | None = None) -> Tool[LeadDeps]:
    return Tool(
        consult_user,
        requires_approval=True,
        description=description,
    )
