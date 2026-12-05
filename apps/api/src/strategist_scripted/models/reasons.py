from __future__ import annotations

from typing import Final

from pydantic_ai.messages import ModelResponsePart, ToolCallPart
from pydantic_ai.models.function import AgentInfo

from strategist.ai.capabilities.tool_reasons import REASON_FIELD

SCRIPTED_REASON: Final = "to answer the request"


def _requires_reason(info: AgentInfo, tool_name: str) -> bool:
    return any(
        REASON_FIELD in tool.parameters_json_schema.get("required", [])
        for tool in info.function_tools
        if tool.name == tool_name
    )


def with_reason[P: ModelResponsePart](part: P, info: AgentInfo) -> P | ToolCallPart:
    match part:
        case ToolCallPart(tool_name=name) if _requires_reason(info, name):
            args = part.args_as_dict()
            return ToolCallPart(
                name,
                {REASON_FIELD: SCRIPTED_REASON, **args},
                tool_call_id=part.tool_call_id,
            )
        case _:
            return part


__all__ = ["SCRIPTED_REASON", "with_reason"]
