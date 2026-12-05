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


def _missed(status: CallStatus) -> str:
    return "Declined" if status == "declined" else "Did not finish"


def _naming(said: str, named: str | None) -> str:
    return said if named is None else f"{said}: {named}"


class ToolWords(CamelModel):
    model_config = ConfigDict(frozen=True)

    verb: str
    one: str
    noun: str
    many: str
    by: tuple[str, ...] | None = None
    doing: str = ""
    base: str = ""
    named_by: str | None = None

    def counted(self, count: int, form: str | None = None) -> str:
        said = self.verb if form is None else form
        return f"{said} {self.one}" if count == 1 else f"{said} {count} {self.many}"

    def tallied(self, count: int) -> str:
        return f"{self.verb} {count} {self.noun if count == 1 else self.many}"

    def told(self, targets: int, calls: int) -> str:
        repeated = targets < calls and self.by != ()
        return self.tallied(targets) if repeated else self.counted(targets)

    def underway(
        self, status: CallStatus, count: int = 1, named: str | None = None
    ) -> str:
        doing = self.counted(count, self.doing)
        if count == 1:
            doing = _naming(doing, named)
        if status == "waiting":
            return f"Waiting for your answer before {_lowered(doing)}"
        return doing

    def done(self, named: str | None) -> str:
        return _naming(self.counted(1), named)

    def missed(self, named: str | None, count: int = 1) -> str:
        said = self.counted(count, self.base)
        return _naming(said, named) if count == 1 else said

    def target_of(self, args: Mapping[str, JsonValue]) -> str | None:
        if self.by is None:
            return None
        return json.dumps([[name, args[name]] for name in self.by if name in args])

    def named_in(self, args: Mapping[str, JsonValue]) -> str | None:
        if self.named_by is None:
            return None
        match args.get(self.named_by):
            case str() as named if named.strip():
                return named
            case _:
                return None


class CallSummary(CamelModel):
    model_config = ConfigDict(frozen=True)

    action: str
    result: str | None = None


class WorkCall(CamelModel):
    model_config = ConfigDict(frozen=True)

    call_id: str
    role: CallRole
    words: ToolWords
    target: str | None = None
    named: str | None = None
    reason: str = ""
    summary: CallSummary | None = None
    told: CallStatus | None = None
    status: CallStatus = "running"

    @property
    def counts(self) -> bool:
        return self.status not in _MISSED

    @property
    def leads(self) -> bool:
        return self.role == "action" and self.status != "corrected"

    @property
    def settled(self) -> bool:
        return self.status not in _OPEN

    @property
    def read_target(self) -> str:
        return self.call_id if self.target is None else self.target

    @property
    def action(self) -> str:
        if self.status in _OPEN:
            return self.words.underway(self.status, named=self.named)
        if not self.counts:
            return self.words.missed(self.named)
        if self.summary is None:
            return self.words.done(self.named)
        return self.summary.action

    @property
    def result(self) -> str | None:
        if self.status in _OPEN:
            return None
        said = None if self.summary is None else self.summary.result
        if self.counts:
            return said
        return said or _missed(self.status)

    def settled_as(self, status: CallStatus) -> Self:
        if self.status not in _OPEN:
            return self
        returned = status == "ok" and self.told is not None
        return self.model_copy(update={"status": self.told if returned else status})

    def said(self, summary: CallSummary, status: CallStatus) -> Self:
        if self.status in _OPEN:
            return self.model_copy(update={"summary": summary, "told": status})
        return self.model_copy(update={"summary": summary, "status": status})


class WorkLine(CamelModel):
    action: str
    result: str | None = None
    reason: str | None = None
    status: CallStatus
    lookups: str | None = None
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


def _lookups_text(calls: Sequence[WorkCall]) -> str | None:
    said = [
        group[0].words.told(_targets(group), len(group))
        for group in _by_kind(_counted(calls))
    ]
    return ", ".join(_lowered(text) for text in said) or None


def _action_line(action: WorkCall, before: Sequence[WorkCall]) -> WorkLine:
    return WorkLine(
        action=action.action,
        result=action.result,
        reason=action.reason or None,
        status=action.status,
        lookups=_lookups_text(before),
        call_ids=[call.call_id for call in [*before, action]],
    )


def _read_said(
    counted: Sequence[WorkCall], group: Sequence[WorkCall]
) -> tuple[str, str | None]:
    status = _status_of(counted or group)
    if len(group) == 1:
        return group[0].action, group[0].result
    if status in _OPEN:
        return counted[0].words.underway(status, _targets(counted)), None
    if counted:
        latest = counted[-1].result if _targets(counted) == 1 else None
        return counted[0].words.told(_targets(counted), len(group)), latest
    last = group[-1]
    return last.words.missed(None, _targets(group)), _missed(last.status)


def _read_line(group: Sequence[WorkCall]) -> WorkLine:
    counted = _counted(group)
    stated = counted or group
    action, result = _read_said(counted, group)
    return WorkLine(
        action=action,
        result=result,
        reason=next((call.reason for call in stated if call.reason), None),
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
            if call.leads:
                lines.append(_action_line(call, pending))
                pending = []
            else:
                pending.append(call)
        return cls(lines=[*lines, *(_read_line(group) for group in _by_kind(pending))])


__all__ = [
    "WORK_LINES_PART",
    "CallRole",
    "CallStatus",
    "CallSummary",
    "ToolWords",
    "WorkCall",
    "WorkLine",
    "WorkLines",
]
