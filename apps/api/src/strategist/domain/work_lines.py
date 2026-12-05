from __future__ import annotations

import json
from collections.abc import Sequence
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

    def counted(self, count: int) -> str:
        return (
            f"{self.verb} {self.one}"
            if count == 1
            else f"{self.verb} {count} {self.many}"
        )

    def tallied(self, count: int) -> str:
        return f"{self.verb} {count} {self.noun if count == 1 else self.many}"

    def missed(self, status: CallStatus) -> str:
        opening = "Declined" if status == "declined" else "Did not finish"
        return f"{opening}: {_lowered(self.counted(1))}"

    def target_of(self, call_id: str, args: JsonValue) -> str:
        if self.by is None:
            return call_id
        match args:
            case dict():
                return json.dumps([args.get(name) for name in self.by])
            case _:
                return call_id


class WorkCall(CamelModel):
    model_config = ConfigDict(frozen=True)

    call_id: str
    role: CallRole
    words: ToolWords
    target: str = ""
    reason: str = ""
    summary: str = ""
    status: CallStatus = "running"

    @property
    def counts(self) -> bool:
        return self.status not in _MISSED

    @property
    def read_target(self) -> str:
        return self.target or self.call_id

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


def _count_words(counted: Sequence[WorkCall], *, tally: bool = False) -> str:
    targets = len({call.read_target for call in counted})
    words = counted[0].words
    return words.tallied(targets) if tally else words.counted(targets)


def _read_facts(counted: Sequence[WorkCall], group: Sequence[WorkCall]) -> str:
    [first, *rest] = counted
    if not rest and len(group) == 1 and first.summary:
        return first.summary
    return _count_words(counted, tally=len(counted) < len(group))


def _lookups_text(calls: Sequence[WorkCall]) -> str:
    said = [_count_words(group) for group in _by_kind(_counted(calls))]
    return ", ".join(_lowered(text) for text in said)


def _action_line(action: WorkCall, before: Sequence[WorkCall]) -> WorkLine:
    return WorkLine(
        facts=action.summary or action.words.counted(1),
        reason=action.reason,
        status=action.status,
        lookups=_lookups_text(before),
        call_ids=[call.call_id for call in [*before, action]],
    )


def _missed_facts(missed: Sequence[WorkCall]) -> str:
    last = missed[-1]
    return last.summary or last.words.missed(last.status)


def _read_line(group: Sequence[WorkCall]) -> WorkLine:
    counted = _counted(group)
    stated = counted or group
    return WorkLine(
        facts=_read_facts(counted, group) if counted else _missed_facts(group),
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
                case "ask":
                    continue
                case "action" if call.counts:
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
