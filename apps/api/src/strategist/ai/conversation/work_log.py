from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any, Final, Literal
from uuid import uuid4

from assistant_core.graph.stream_events import ToolSummaryPayload
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Discriminator, Field, JsonValue, TypeAdapter
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.agents.tool_declarations import TOOL_EFFECTS, TOOL_WORDS
from strategist.ai.capabilities.tool_reasons import reason_of
from strategist.domain.work_lines import (
    WORK_LINES_PART,
    CallStatus,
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


@dataclass
class WorkLog:
    part_id: str = field(default_factory=lambda: f"work-lines-{uuid4()}")
    calls: dict[str, WorkCall] = field(default_factory=dict)
    shown: WorkLines = field(default_factory=WorkLines)

    def saw(self, chunk: Mapping[str, Any]) -> list[dict[str, Any]]:
        match chunk:
            case {"type": str(kind)} if kind in _KINDS:
                self._seen(_SEEN.validate_python(chunk))
                return self._lines()
            case _:
                return []

    def _seen(self, seen: _Seen) -> None:
        match seen:
            case _Called(tool_call_id=call_id, tool_name=name) if name in TOOL_EFFECTS:
                words = TOOL_WORDS[name]
                self.calls[call_id] = WorkCall(
                    call_id=call_id,
                    role=TOOL_EFFECTS[name].role,
                    words=words,
                    target=words.target_of(seen.input),
                    reason=reason_of(seen.input),
                )
            case _Refused(tool_call_id=call_id, tool_name=name) if name in TOOL_EFFECTS:
                self.calls[call_id] = WorkCall(
                    call_id=call_id,
                    role=TOOL_EFFECTS[name].role,
                    words=TOOL_WORDS[name],
                    status="corrected",
                )
            case _Settled(type=kind, tool_call_id=call_id):
                self._settle(call_id, _STATUS_OF[kind])
            case _Said(data=said) if said.tool_call_id in self.calls:
                held = self.calls[said.tool_call_id]
                self.calls[said.tool_call_id] = held.said(said.summary, said.status)
            case _:
                return

    def _settle(self, call_id: str, status: CallStatus) -> None:
        if call_id in self.calls:
            self.calls[call_id] = self.calls[call_id].settled_as(status)

    def _lines(self) -> list[dict[str, Any]]:
        lines = WorkLines.of(list(self.calls.values()))
        if lines == self.shown:
            return []
        self.shown = lines
        part = DataChunk(
            type=WORK_LINES_PART,
            id=self.part_id,
            data=lines.model_dump(by_alias=True, mode="json"),
        )
        return [part.model_dump(by_alias=True, mode="json", exclude_none=True)]


__all__ = ["WorkLog"]
