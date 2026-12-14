from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final, Literal, Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue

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
    doing: str = ""
    base: str = ""
    named_by: str | None = None

    def _said(self, form: str, named: str | None) -> str:
        return _naming(f"{form} {self.one}", named)

    def underway(self, status: CallStatus, named: str | None) -> str:
        doing = self._said(self.doing, named)
        if status == "waiting":
            return f"Waiting for your answer before {_lowered(doing)}"
        return doing

    def done(self, named: str | None) -> str:
        return self._said(self.verb, named)

    def missed(self, named: str | None) -> str:
        return self._said(self.base, named)

    def named_in(self, args: Mapping[str, JsonValue]) -> str | None:
        if self.named_by is None:
            return None
        current: object = args
        for part in self.named_by.split("."):
            if not isinstance(current, Mapping) or part not in current:
                return None
            current = current[part]
        match current:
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
    words: ToolWords
    named: str | None = None
    reason: str = ""
    summary: CallSummary | None = None
    told: CallStatus | None = None
    status: CallStatus = "running"
    waiting: str | None = None

    @property
    def counts(self) -> bool:
        return self.status not in _MISSED

    @property
    def settled(self) -> bool:
        return self.status not in _OPEN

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

    @property
    def shown_wait(self) -> str | None:
        return self.waiting if self.status == "running" else None

    def waiting_on(self, wait: str | None) -> Self:
        return self.model_copy(update={"waiting": wait})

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
    call_ids: list[str]
    waiting: str | None = None

    @classmethod
    def of(cls, call: WorkCall) -> WorkLine:
        action = call.action
        reason: str | None = call.reason or None
        if (
            action in ("Searched available searches", "Searching available searches")
            and reason
        ):
            prefix = (
                "Searching catalog: "
                if action.startswith("Searching")
                else "Searched catalog: "
            )
            action = f"{prefix}{reason}"
            reason = None
        return cls(
            action=action,
            result=call.result,
            reason=reason,
            status=call.status,
            call_ids=[call.call_id],
            waiting=call.shown_wait,
        )


class WorkLines(CamelModel):
    lines: list[WorkLine] = Field(default_factory=list)

    @classmethod
    def of(cls, calls: Sequence[WorkCall]) -> WorkLines:
        return cls(lines=[WorkLine.of(call) for call in calls])


__all__ = [
    "WORK_LINES_PART",
    "CallStatus",
    "CallSummary",
    "ToolWords",
    "WorkCall",
    "WorkLine",
    "WorkLines",
]
