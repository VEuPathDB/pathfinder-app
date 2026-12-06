from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.capabilities.abstract import AbstractCapability, WrapToolExecuteHandler
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import AgentDepsT, ToolDefinition

_running: ContextVar[str | None] = ContextVar("strategist_running_call", default=None)


def running_call_id() -> str | None:
    return _running.get()


@contextmanager
def running_call(call_id: str) -> Iterator[None]:
    token = _running.set(call_id)
    try:
        yield
    finally:
        _running.reset(token)


@dataclass
class RunningCall(AbstractCapability[AgentDepsT]):
    async def wrap_tool_execute(
        self,
        ctx: RunContext[AgentDepsT],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: dict[str, Any],
        handler: WrapToolExecuteHandler,
    ) -> Any:
        del ctx, tool_def
        with running_call(call.tool_call_id):
            return await handler(args)


__all__ = ["RunningCall", "running_call", "running_call_id"]
