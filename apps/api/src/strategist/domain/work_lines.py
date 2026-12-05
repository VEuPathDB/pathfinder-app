from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Final, Literal, Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue

type CallRole = Literal["lookup", "action", "ask"]
type CallStatus = Literal[
    "running", "waiting", "ok", "empty", "warn", "corrected", "failed", "declined"
]

WORK_LINES_PART: Final = "data-work-lines"
_OPEN: Final[frozenset[CallStatus]] = frozenset({"running", "waiting"})
_MISSED: Final[frozenset[CallStatus]] = frozenset({"corrected", "failed", "declined"})


def _lowered(text: str) -> str:
    return text[:1].lower() + text[1:]


class ToolWords(CamelModel):
    model_config = ConfigDict(frozen=True)

    verb: str
    one: str
    noun: str
    many: str
    by: tuple[str, ...] | None = None
    doing: str = ""

    def counted(self, count: int) -> str:
        return (
            f"{self.verb} {self.one}"
            if count == 1
            else f"{self.verb} {count} {self.many}"
        )

    def tallied(self, count: int) -> str:
        return f"{self.verb} {count} {self.noun if count == 1 else self.many}"

    def told(self, targets: int, calls: int) -> str:
        repeated = targets < calls and self.by != ()
        return self.tallied(targets) if repeated else self.counted(targets)

    def underway(self, status: CallStatus, count: int = 1) -> str:
        what = self.one if count == 1 else f"{count} {self.many}"
        doing = f"{self.doing} {what}"
        if status == "waiting":
            return f"Waiting for your answer before {_lowered(doing)}"
        return doing

    def missed(self, status: CallStatus, count: int = 1) -> str:
        opening = "Declined" if status == "declined" else "Did not finish"
        return f"{opening}: {_lowered(self.counted(count))}"

    def target_of(self, args: Mapping[str, JsonValue]) -> str | None:
        if self.by is None:
            return None
        return json.dumps([[name, args[name]] for name in self.by if name in args])


class WorkCall(CamelModel):
    model_config = ConfigDict(frozen=True)

    call_id: str
    role: CallRole
    words: ToolWords
    target: str | None = None
    reason: str = ""
    summary: str = ""
    told: CallStatus | None = None
    status: CallStatus = "running"

    @property
    def counts(self) -> bool:
        return self.status not in _MISSED

    @property
    def settled(self) -> bool:
        return self.status not in _OPEN

    @property
    def read_target(self) -> str:
        return self.call_id if self.target is None else self.target

    @property
    def stated(self) -> str:
        if self.status in _OPEN:
            return self.words.underway(self.status)
        if self.summary:
            return self.summary
        if self.counts:
            return self.words.counted(1)
        return self.words.missed(self.status)

    def settled_as(self, status: CallStatus) -> Self:
        if self.status not in _OPEN:
            return self
        returned = status == "ok" and self.told is not None
        return self.model_copy(update={"status": self.told if returned else status})

    def said(self, summary: str, status: CallStatus) -> Self:
        if self.status in _OPEN:
            return self.model_copy(update={"summary": summary, "told": status})
        return self.model_copy(update={"summary": summary, "status": status})


class WorkLine(CamelModel):
    facts: str
    reason: str = ""
    status: CallStatus
    lookups: str = ""
    call_ids: list[str]


def _counted(calls: Sequence[WorkCall]) -> list[WorkCall]:
    return [call for call in calls if call.counts]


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


def _targets(calls: Sequence[WorkCall]) -> int:
    return len({call.read_target for call in calls})


def _read_facts(counted: Sequence[WorkCall], group: Sequence[WorkCall]) -> str:
    if len(group) == 1:
        return group[0].stated
    return counted[0].words.told(_targets(counted), len(group))


def _lookups_text(calls: Sequence[WorkCall]) -> str:
    said = [
        group[0].words.told(_targets(group), len(group))
        for group in _by_kind(_counted(calls))
    ]
    return ", ".join(_lowered(text) for text in said)


def _action_line(action: WorkCall, before: Sequence[WorkCall]) -> WorkLine:
    return WorkLine(
        facts=action.stated,
        reason=action.reason,
        status=action.status,
        lookups=_lookups_text(before),
        call_ids=[call.call_id for call in [*before, action]],
    )


def _missed_facts(missed: Sequence[WorkCall]) -> str:
    if len(missed) == 1:
        return missed[0].stated
    last = missed[-1]
    return last.words.missed(last.status, _targets(missed))


def _read_text(counted: Sequence[WorkCall], group: Sequence[WorkCall]) -> str:
    status = _status_of(counted or group)
    if status in _OPEN:
        return counted[0].words.underway(status, _targets(counted))
    return _read_facts(counted, group) if counted else _missed_facts(group)


def _read_line(group: Sequence[WorkCall]) -> WorkLine:
    counted = _counted(group)
    stated = counted or group
    return WorkLine(
        facts=_read_text(counted, group),
        reason=next((call.reason for call in stated if call.reason), ""),
        status=_status_of(stated),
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
                case "action" if call.status != "corrected":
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
