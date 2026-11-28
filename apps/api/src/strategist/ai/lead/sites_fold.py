from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic_ai.capabilities.abstract import (
    AbstractCapability,
    WrapToolExecuteHandler,
)
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import RunContext, ToolDefinition

from strategist.ai.lead.answered_strategy import take_the_sites_fold
from strategist.ai.lead.sub_agent_tools import LeadDeps


@dataclass
class TakeTheSitesFold(AbstractCapability[LeadDeps]):
    async def wrap_tool_execute(
        self,
        ctx: RunContext[LeadDeps],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: Any,
        handler: WrapToolExecuteHandler,
    ) -> Any:
        del call, tool_def
        runtime = ctx.deps.runtime
        try:
            return await handler(args)
        finally:
            await take_the_sites_fold(
                ctx.deps.state, runtime.strategy_session, site_id=runtime.site_id
            )


__all__ = ["TakeTheSitesFold"]
