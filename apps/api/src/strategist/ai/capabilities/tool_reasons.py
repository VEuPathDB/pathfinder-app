from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Annotated, Any, Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    TypeAdapter,
    ValidationError,
)
from pydantic_ai import RunContext
from pydantic_ai.capabilities.abstract import AbstractCapability, RawToolArgs
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import ToolDefinition

from strategist.ai.agents.tool_declarations import TOOL_EFFECTS

REASON_FIELD: Final = "reason"
_SAY_WHY: Final = (
    f"Say in a few words why you make this call, in the {REASON_FIELD} field."
)
_PLAIN: Final = "A reason is a few words with no digit; the line states the counts."
_ARGS: Final = TypeAdapter(dict[str, Any])

type Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=80, pattern=r"^\D*$"),
    Field(description="Why you make this call, in a few plain words, with no number."),
]
_REASON_SCHEMA: Final = TypeAdapter(Reason).json_schema()


class _Stated(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reason: Reason = ""


def _parsed(args: RawToolArgs) -> dict[str, Any]:
    match args:
        case "":
            return {}
        case str():
            return _ARGS.validate_json(args)
        case _:
            return dict(args)


def reason_of(args: Mapping[str, JsonValue]) -> str:
    return _Stated.model_validate(args).reason


def _requires(tool_name: str) -> bool:
    return TOOL_EFFECTS[tool_name].role == "action"


def _with_reason(tool_def: ToolDefinition) -> ToolDefinition:
    schema = tool_def.parameters_json_schema
    required = [*schema.get("required", [])]
    if _requires(tool_def.name):
        required.append(REASON_FIELD)
    properties = {**schema.get("properties", {}), REASON_FIELD: _REASON_SCHEMA}
    return replace(
        tool_def,
        parameters_json_schema={
            **schema,
            "properties": properties,
            "required": required,
        },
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
        del ctx, call
        stated = _parsed(args)
        try:
            said = _Stated.model_validate(
                {REASON_FIELD: stated.pop(REASON_FIELD, None) or ""}
            ).reason
        except ValidationError as error:
            raise ModelRetry(_PLAIN) from error
        if not said and _requires(tool_def.name):
            raise ModelRetry(_SAY_WHY)
        return stated


__all__ = ["REASON_FIELD", "ToolReasons", "reason_of"]
