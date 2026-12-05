from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal, Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

type CallRole = Literal["lookup", "action", "ask"]
type CallStatus = Literal[
    "running", "waiting", "ok", "empty", "warn", "corrected", "failed"
]

WORK_LINES_PART: Final = "data-work-lines"
_OPEN: Final[frozenset[CallStatus]] = frozenset({"running", "waiting"})
_MISSED: Final[frozenset[CallStatus]] = frozenset({"corrected", "failed"})


class ToolWords(CamelModel):
    model_config = ConfigDict(frozen=True)

    verb: str
    one: str
    many: str

    def counted(self, count: int) -> str:
        return (
            f"{self.verb} {self.one}"
            if count == 1
            else f"{self.verb} {count} {self.many}"
        )


class WorkCall(CamelModel):
    model_config = ConfigDict(frozen=True)

    call_id: str
    role: CallRole
    words: ToolWords
    reason: str = ""
    summary: str = ""
    status: CallStatus = "running"

    @property
    def missed(self) -> bool:
        return self.status in _MISSED

    def settled_as(self, status: CallStatus) -> Self:
        if self.status not in _OPEN:
            return self
        return self.model_copy(update={"status": status})

    def said(self, summary: str, status: CallStatus) -> Self:
        return self.model_copy(update={"summary": summary, "status": status})


class WorkLine(CamelModel):
    facts: str
    reason: str = ""
    status: CallStatus
    lookups: str = ""
    call_ids: list[str]


def _status_of(calls: Sequence[WorkCall]) -> CallStatus:
    for open_status in ("running", "waiting"):
        if any(call.status == open_status for call in calls):
            return open_status
    return calls[-1].status


def _by_kind(calls: Sequence[WorkCall]) -> list[list[WorkCall]]:
    groups: dict[ToolWords, list[WorkCall]] = {}
    for call in calls:
        groups.setdefault(call.words, []).append(call)
    return list(groups.values())


def _lookups_text(calls: Sequence[WorkCall]) -> str:
    found = [call for call in calls if not call.missed]
    said = [group[0].words.counted(len(group)) for group in _by_kind(found)]
    return ", ".join(text[:1].lower() + text[1:] for text in said)


def _action_line(action: WorkCall, before: Sequence[WorkCall]) -> WorkLine:
    return WorkLine(
        facts=action.summary or action.words.counted(1),
        reason=action.reason,
        status=action.status,
        lookups=_lookups_text(before),
        call_ids=[call.call_id for call in [*before, action]],
    )


def _read_line(group: Sequence[WorkCall]) -> WorkLine:
    [first, *rest] = group
    facts = (
        first.summary if not rest and first.summary else first.words.counted(len(group))
    )
    return WorkLine(
        facts=facts,
        reason=next((call.reason for call in group if call.reason), ""),
        status=_status_of(group),
        call_ids=[call.call_id for call in group],
    )


class WorkLines(CamelModel):
    lines: list[WorkLine] = Field(default_factory=list)

    @classmethod
    def of(cls, calls: Sequence[WorkCall]) -> WorkLines:
        lines: list[WorkLine] = []
        pending: list[WorkCall] = []
        for call in calls:
            match call.role:
                case "ask":
                    continue
                case "action" if not call.missed:
                    lines.append(_action_line(call, pending))
                    pending = []
                case _:
                    pending.append(call)
        return cls(lines=[*lines, *(_read_line(group) for group in _by_kind(pending))])


__all__ = [
    "WORK_LINES_PART",
    "CallRole",
    "CallStatus",
    "ToolWords",
    "WorkCall",
    "WorkLine",
    "WorkLines",
]
