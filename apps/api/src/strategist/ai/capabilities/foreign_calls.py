from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from assistant_core.graph.thread_history import with_foreign_calls_as_text
from pydantic_ai import RunContext
from pydantic_ai.capabilities import AbstractCapability
from pydantic_ai.models import ModelRequestContext


@dataclass
class ForeignCallsAsText(AbstractCapability[Any]):
    async def before_model_request(
        self, ctx: RunContext[Any], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        parameters = request_context.model_request_parameters
        offered = frozenset(
            tool.name for tool in [*parameters.function_tools, *parameters.output_tools]
        )
        return replace(
            request_context,
            messages=with_foreign_calls_as_text(request_context.messages, offered),
        )


__all__ = ["ForeignCallsAsText"]
