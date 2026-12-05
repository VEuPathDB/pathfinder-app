from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from assistant_core.graph.tool_summary import truncate_summary
from pydantic import JsonValue, TypeAdapter
from pydantic_ai import RunContext
from pydantic_ai.capabilities.abstract import AbstractCapability, RawToolArgs
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition

REASON_FIELD: Final = "reason"
_REASON_LIMIT: Final = 80
_REASON_SCHEMA: Final[dict[str, Any]] = {
    "type": "string",
    "maxLength": _REASON_LIMIT,
    "description": "Why you make this call, in a few plain words.",
}
_ARGS: Final = TypeAdapter(dict[str, Any])


def _parsed(args: RawToolArgs) -> dict[str, Any]:
    match args:
        case "":
            return {}
        case str():
            return _ARGS.validate_json(args)
        case _:
            return dict(args)


def reason_of(args: Mapping[str, JsonValue]) -> str:
    match args.get(REASON_FIELD):
        case str() as said:
            return truncate_summary(said, limit=_REASON_LIMIT)
        case _:
            return ""


def _with_reason(tool_def: ToolDefinition) -> ToolDefinition:
    schema = tool_def.parameters_json_schema
    properties = {REASON_FIELD: _REASON_SCHEMA, **schema.get("properties", {})}
    return replace(
        tool_def, parameters_json_schema={**schema, "properties": properties}
    )


@dataclass
class ToolReasons[DepsT](AbstractCapability[DepsT]):
    async def prepare_tools(
        self, ctx: RunContext[DepsT], tool_defs: list[ToolDefinition]
    ) -> list[ToolDefinition]:
        del ctx
        return [_with_reason(tool_def) for tool_def in tool_defs]

    async def before_tool_validate(
        self,
        ctx: RunContext[DepsT],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: RawToolArgs,
    ) -> RawToolArgs:
        del ctx, call, tool_def
        stated = _parsed(args)
        stated.pop(REASON_FIELD, None)
        return stated


__all__ = ["REASON_FIELD", "ToolReasons", "reason_of"]
