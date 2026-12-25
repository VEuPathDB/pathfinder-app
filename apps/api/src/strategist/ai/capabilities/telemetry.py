"""Per-turn tool-surface diagnostics capability and TurnTelemetry builder."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from assistant_core.platform.telemetry import TurnTelemetry
from assistant_core.platform.types import PaidBy, ReasoningEffort
from pydantic import BaseModel, ValidationError
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.capabilities import (
    AbstractCapability,
    RawToolArgs,
    ValidatedToolArgs,
    WrapToolExecuteHandler,
    WrapToolValidateHandler,
)
from pydantic_ai.exceptions import ToolRetryError
from pydantic_ai.messages import ToolCallPart, ToolReturn
from pydantic_ai.tools import ToolDefinition

from strategist.ai.capabilities.metering import SpendMeter

_TOP_TOOLS_CAP = 10


def _result_chars(result: Any) -> int:
    value = result.return_value if isinstance(result, ToolReturn) else result
    if isinstance(value, str):
        return len(value)
    if isinstance(value, BaseModel):
        return len(json.dumps(value.model_dump(mode="json"), default=str))
    return len(json.dumps(value, default=str))


@dataclass
class TurnDiagnosticStats:
    """Mutable counters shared across capability copies within a single run."""

    offered_tools_count: int = 0
    offered_tools_chars: int = 0
    tool_retries: int = 0
    tool_result_chars_by_tool: dict[str, int] = field(default_factory=dict)
    started_at: float = field(default_factory=time.monotonic)
    _last_tool_defs: tuple[ToolDefinition, ...] | None = None
    _last_tool_chars: int = 0


@dataclass
class TurnDiagnostics(AbstractCapability[Any]):
    """Observes offered tool schemas, tool retries, and returned payload sizes."""

    stats: TurnDiagnosticStats = field(default_factory=TurnDiagnosticStats)

    async def prepare_tools(
        self, ctx: RunContext[Any], tool_defs: list[ToolDefinition]
    ) -> list[ToolDefinition]:
        del ctx
        snapshot = tuple(tool_defs)
        if snapshot == self.stats._last_tool_defs:
            chars = self.stats._last_tool_chars
        else:
            chars = sum(
                len(
                    json.dumps(
                        {
                            "name": tool.name,
                            "description": tool.description or "",
                            "parameters": tool.parameters_json_schema,
                        },
                        separators=(",", ":"),
                    )
                )
                for tool in snapshot
            )
            self.stats._last_tool_defs = snapshot
            self.stats._last_tool_chars = chars
        self.stats.offered_tools_count = max(
            self.stats.offered_tools_count, len(snapshot)
        )
        self.stats.offered_tools_chars = max(self.stats.offered_tools_chars, chars)
        return tool_defs

    async def after_tool_execute(
        self,
        ctx: RunContext[Any],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        result: Any,
    ) -> Any:
        del ctx, call, args
        prev = self.stats.tool_result_chars_by_tool.get(tool_def.name, 0)
        self.stats.tool_result_chars_by_tool[tool_def.name] = prev + _result_chars(
            result
        )
        return result

    async def wrap_tool_execute(
        self,
        ctx: RunContext[Any],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> Any:
        del ctx, call, tool_def
        try:
            return await handler(args)
        except ToolRetryError, ModelRetry, ValidationError:
            self.stats.tool_retries += 1
            raise

    async def wrap_tool_validate(
        self,
        ctx: RunContext[Any],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: RawToolArgs,
        handler: WrapToolValidateHandler,
    ) -> ValidatedToolArgs:
        del ctx, call, tool_def
        try:
            return await handler(args)
        except ToolRetryError, ModelRetry, ValidationError:
            self.stats.tool_retries += 1
            raise


def _top_tools(chars_by_tool: dict[str, int]) -> dict[str, int]:
    ranked = sorted(chars_by_tool.items(), key=lambda pair: (-pair[1], pair[0]))
    return dict(ranked[:_TOP_TOOLS_CAP])


def build_turn_telemetry(
    *,
    meter: SpendMeter,
    diagnostics: TurnDiagnostics,
    model_id: str,
    reasoning_effort: ReasoningEffort | None,
    paid_by: PaidBy,
) -> TurnTelemetry:
    """Assemble persisted TurnTelemetry from metered usage and tool diagnostics."""
    stats = diagnostics.stats
    elapsed = round(max(0.0, time.monotonic() - stats.started_at), 3)
    top_tools = _top_tools(stats.tool_result_chars_by_tool)
    return TurnTelemetry(
        input_uncached_tokens=meter.input_uncached_tokens,
        cache_read_tokens=meter.cache_read_tokens,
        cache_write_tokens=meter.cache_write_tokens,
        output_visible_tokens=meter.output_visible_tokens,
        output_reasoning_tokens=meter.output_reasoning_tokens,
        embedding_tokens=meter.embedding_tokens,
        requests=meter.requests,
        tool_calls=meter.tool_calls,
        tool_retries=stats.tool_retries,
        offered_tools_count=stats.offered_tools_count,
        offered_tools_chars=stats.offered_tools_chars,
        model_id=model_id or None,
        reasoning_effort=reasoning_effort,
        paid_by=paid_by,
        wall_seconds=elapsed,
        top_tool_payload_chars=top_tools or None,
    )


def _sum_opt(left: int | None, right: int) -> int | None:
    if left is None and right == 0:
        return None
    return (left or 0) + right


def merge_turn_telemetry(
    existing: TurnTelemetry | None, *, meter: SpendMeter
) -> TurnTelemetry | None:
    """Add post-run spend (e.g. scratchpad compaction) to the turn's telemetry."""
    if existing is None or (meter.tokens == 0 and meter.cost_usd == 0):
        return existing
    return existing.model_copy(
        update={
            "input_uncached_tokens": _sum_opt(
                existing.input_uncached_tokens, meter.input_uncached_tokens
            ),
            "cache_read_tokens": _sum_opt(
                existing.cache_read_tokens, meter.cache_read_tokens
            ),
            "cache_write_tokens": _sum_opt(
                existing.cache_write_tokens, meter.cache_write_tokens
            ),
            "output_visible_tokens": _sum_opt(
                existing.output_visible_tokens, meter.output_visible_tokens
            ),
            "output_reasoning_tokens": _sum_opt(
                existing.output_reasoning_tokens, meter.output_reasoning_tokens
            ),
            "embedding_tokens": _sum_opt(
                existing.embedding_tokens, meter.embedding_tokens
            ),
            "requests": _sum_opt(existing.requests, meter.requests),
            "tool_calls": _sum_opt(existing.tool_calls, meter.tool_calls),
        }
    )


__all__ = [
    "TurnDiagnosticStats",
    "TurnDiagnostics",
    "build_turn_telemetry",
    "merge_turn_telemetry",
]
