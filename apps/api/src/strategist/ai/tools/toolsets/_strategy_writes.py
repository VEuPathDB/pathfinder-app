from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from pydantic_ai import RunContext
from pydantic_ai.toolsets.abstract import ToolsetTool
from pydantic_ai.toolsets.wrapper import WrapperToolset

from strategist.ai.agents.tool_vocabulary import READ_ONLY_TOOLS
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.written import (
    WrittenStrategy,
    searches_added_since,
    written_strategy,
)


def record_writes_since(
    markers: TurnMarkers, session: StrategySession, before: WrittenStrategy
) -> None:
    if written_strategy(session) == before:
        return
    markers.record_strategy_write()
    markers.record_added_searches(
        searches_added_since(session, before), standing=session.step_ids()
    )


class HoldsTheStrategy(Protocol):
    @property
    def turn_markers(self) -> TurnMarkers: ...

    @property
    def strategy_session(self) -> StrategySession: ...


@dataclass
class StrategyWritesToolset[DepsT: HoldsTheStrategy](WrapperToolset[DepsT]):
    reads: frozenset[str] = READ_ONLY_TOOLS

    @property
    def id(self) -> str | None:
        return None

    async def call_tool(
        self,
        name: str,
        tool_args: dict[str, Any],
        ctx: RunContext[DepsT],
        tool: ToolsetTool[DepsT],
    ) -> Any:
        if name in self.reads:
            return await self.wrapped.call_tool(name, tool_args, ctx, tool)
        session = ctx.deps.strategy_session
        before = written_strategy(session)
        try:
            return await self.wrapped.call_tool(name, tool_args, ctx, tool)
        finally:
            record_writes_since(ctx.deps.turn_markers, session, before)
