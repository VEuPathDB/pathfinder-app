from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any, Final, Literal

from assistant_core.graph.stream_events import ToolSummaryPayload
from assistant_core.graph.tool_summary import truncate_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Discriminator, Field, JsonValue, TypeAdapter
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.agents.tool_declarations import TOOL_EFFECTS, TOOL_WORDS
from strategist.ai.capabilities.tool_reasons import reason_of
from strategist.domain.work_lines import (
    WORK_LINES_PART,
    CallStatus,
    CallSummary,
    WorkCall,
    WorkLines,
)

type _SettledKind = Literal[
    "tool-output-available",
    "tool-output-error",
    "tool-output-denied",
    "tool-approval-request",
]

_STATUS_OF: Final[dict[_SettledKind, CallStatus]] = {
    "tool-output-available": "ok",
    "tool-output-error": "failed",
    "tool-output-denied": "declined",
    "tool-approval-request": "waiting",
}


class _Called(CamelModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["tool-input-available"]
    tool_call_id: str
    tool_name: str
    input: dict[str, JsonValue] = Field(default_factory=dict)


class _Refused(CamelModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["tool-input-error"]
    tool_call_id: str
    tool_name: str


class _Settled(CamelModel):
    model_config = ConfigDict(extra="ignore")

    type: _SettledKind
    tool_call_id: str


class _Said(CamelModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["data-tool-summary"]
    data: ToolSummaryPayload


type _Seen = _Called | _Refused | _Settled | _Said

_SEEN: Final = TypeAdapter[_Seen](Annotated[_Seen, Discriminator("type")])
_KINDS: Final = frozenset(
    {"tool-input-available", "tool-input-error", "data-tool-summary", *_STATUS_OF}
)


def _shown(name: str) -> bool:
    return name in TOOL_EFFECTS and TOOL_EFFECTS[name].role != "ask"


def _named(name: str, args: Mapping[str, JsonValue]) -> str | None:
    named = TOOL_WORDS[name].named_in(args)
    return None if named is None else truncate_summary(named) or None


@dataclass(frozen=True)
class _Segment:
    span: int
    calls: list[str] = field(default_factory=list)


def _homed(
    segments: list[_Segment], held: list[list[WorkCall]]
) -> list[list[WorkCall]]:
    homes: list[list[WorkCall]] = [[] for _ in segments]
    lead: tuple[int, int] | None = None
    placed: list[tuple[int, WorkCall]] = []
    for index in reversed(range(len(segments))):
        span = segments[index].span
        if lead is not None and lead[0] != span:
            lead = None
        for call in reversed(held[index]):
            if call.leads:
                lead = (span, index)
            placed.append((index if lead is None else lead[1], call))
    for home, call in reversed(placed):
        homes[home].append(call)
    return homes


@dataclass
class WorkLog:
    calls: dict[str, WorkCall] = field(default_factory=dict)
    segments: list[_Segment] = field(default_factory=list)
    spans: int = 0
    talked: bool = True
    thought: bool = False
    parked: bool = False
    shown: dict[str, WorkLines] = field(default_factory=dict)

    def saw(self, chunk: Mapping[str, Any]) -> list[dict[str, Any]]:
        match chunk:
            case {"type": "text-start"}:
                self.talked = True
                return []
            case {"type": "reasoning-delta", "delta": str(delta)} if delta.strip():
                self.thought = True
                return []
            case {"type": "data-background-task-started"}:
                self.parked = True
                return self._lines()
            case {"type": str(kind)} if kind in _KINDS:
                self.parked = self.parked or kind == "tool-approval-request"
                self._seen(_SEEN.validate_python(chunk))
                return self._lines()
            case _:
                return []

    def _seen(self, seen: _Seen) -> None:
        match seen:
            case _Called(tool_call_id=call_id, tool_name=name) if _shown(name):
                words = TOOL_WORDS[name]
                self._record(
                    WorkCall(
                        call_id=call_id,
                        role=TOOL_EFFECTS[name].role,
                        words=words,
                        target=words.target_of(seen.input),
                        named=_named(name, seen.input),
                        reason=reason_of(seen.input),
                    )
                )
            case _Refused(tool_call_id=call_id, tool_name=name) if _shown(name):
                self._record(
                    WorkCall(
                        call_id=call_id,
                        role=TOOL_EFFECTS[name].role,
                        words=TOOL_WORDS[name],
                        status="corrected",
                    )
                )
            case _Settled(type=kind, tool_call_id=call_id):
                self._settle(call_id, _STATUS_OF[kind])
            case _Said(data=said) if said.tool_call_id in self.calls:
                held = self.calls[said.tool_call_id]
                told = CallSummary(action=said.action, result=said.result)
                self.calls[said.tool_call_id] = held.said(told, said.status)
            case _:
                return

    def _record(self, call: WorkCall) -> None:
        if call.call_id not in self.calls:
            self.spans += self.talked
            if self.talked or self.thought:
                self.segments.append(_Segment(span=self.spans))
                self.talked = self.thought = False
            self.segments[-1].calls.append(call.call_id)
        self.calls[call.call_id] = call

    def _settle(self, call_id: str, status: CallStatus) -> None:
        if call_id in self.calls:
            self.calls[call_id] = self.calls[call_id].settled_as(status)

    def _grouped(self) -> list[tuple[str, list[WorkCall]]]:
        held = [[self.calls[call_id] for call_id in seg.calls] for seg in self.segments]
        waiting = [call for calls in held for call in calls if not call.settled]
        if self.parked:
            held = [[call for call in calls if call.settled] for calls in held]
        groups = [
            (next(call.call_id for call in own if call in homed), homed)
            for own, homed in zip(held, _homed(self.segments, held), strict=True)
            if homed
        ]
        if self.parked and waiting:
            groups.append((waiting[0].call_id, waiting))
        return groups

    def _lines(self) -> list[dict[str, Any]]:
        current = {
            f"work-lines-{key}": WorkLines.of(group) for key, group in self._grouped()
        }
        gone = {
            part_id: WorkLines() for part_id in self.shown if part_id not in current
        }
        changed = {
            part_id: lines
            for part_id, lines in (current | gone).items()
            if self.shown.get(part_id, WorkLines()) != lines
        }
        self.shown |= changed
        return [
            DataChunk(
                type=WORK_LINES_PART,
                id=part_id,
                data=lines.model_dump(by_alias=True, mode="json"),
            ).model_dump(by_alias=True, mode="json", exclude_none=True)
            for part_id, lines in changed.items()
        ]


__all__ = ["WorkLog"]
