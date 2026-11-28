from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from assistant_core.platform.logging import get_logger
from pydantic_ai.capabilities.abstract import (
    AbstractCapability,
    WrapToolExecuteHandler,
)
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import RunContext, ToolDefinition

from strategist.ai.lead.answered_strategy import take_the_sites_fold
from strategist.ai.lead.sub_agent_tools import LeadDeps

logger = get_logger(__name__)


async def _take_the_fold(deps: LeadDeps) -> None:
    runtime = deps.runtime
    await take_the_sites_fold(
        deps.state, runtime.strategy_session, site_id=runtime.site_id
    )


async def _take_the_fold_beside_a_failure(deps: LeadDeps, tool_name: str) -> None:
    try:
        await _take_the_fold(deps)
    except Exception:
        logger.exception(
            "site fold unread after a tool failure",
            tool_name=tool_name,
            site_id=deps.runtime.site_id,
        )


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
        del tool_def
        try:
            result = await handler(args)
        except BaseException:
            await _take_the_fold_beside_a_failure(ctx.deps, call.tool_name)
            raise
        await _take_the_fold(ctx.deps)
        return result


__all__ = ["TakeTheSitesFold"]
