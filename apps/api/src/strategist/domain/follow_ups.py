from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal, Self
from uuid import UUID

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue, model_validator
from veupathdb.domain.strategy import CombineOp, StrategyStep

from strategist.domain.strategy.revision import step_revision

type RowKind = Literal[
    "add_step", "replace_step", "remove_step", "change_value", "finish", "other"
]

FINISH_LABEL: Final = "Finish the rest with your best guesses"
FOLLOW_UPS_PART: Final = "data-follow-ups"
STALE: Final = "stale"

_OPENING_OF: Final[dict[CombineOp, str]] = {
    CombineOp.INTERSECT: "Keep those ",
    CombineOp.UNION: "Add ",
    CombineOp.MINUS: "Remove those ",
}
_CHANGES: Final = frozenset({"replace_step", "remove_step", "change_value"})


def _refuse(message: str) -> None:
    raise ValueError(message)


class FollowUpRow(CamelModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str = Field(min_length=1)
    kind: RowKind
    search_name: str | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    operator: CombineOp | None = None
    display_name: str | None = None
    target_step_id: str | None = None
    count: int | None = Field(default=None, ge=0)
    target_revision: str | None = None

    @model_validator(mode="after")
    def _holds_what_its_kind_applies(self) -> Self:
        if self.kind in _CHANGES and (
            self.target_step_id is None or self.target_revision is None
        ):
            _refuse(f"a {self.kind} row names its target step and its revision")
        match self.kind:
            case "add_step":
                self._joins_as_its_label_says()
            case "replace_step" if self.search_name is None:
                _refuse("a replace_step row names its search")
            case "change_value" if not self.parameters:
                _refuse("a change_value row names a value")
            case "finish" if self.label != FINISH_LABEL:
                _refuse(f"a finish row says {FINISH_LABEL!r}")
            case _:
                pass
        return self

    def _joins_as_its_label_says(self) -> None:
        if self.search_name is None or self.operator is None:
            _refuse("an add_step row names its search and its operator")
            return
        if self.operator not in _OPENING_OF:
            _refuse("an add_step row joins by INTERSECT, UNION or MINUS")
            return
        opening = _OPENING_OF[self.operator]
        if not self.label.startswith(opening):
            _refuse(
                f"an add_step row joined by {self.operator} starts with {opening!r}"
            )

    def stale_against(self, steps: dict[str, StrategyStep]) -> bool:
        if self.target_step_id is None:
            return False
        return self.target_revision != step_revision(steps, self.target_step_id)


class FollowUpRows(CamelModel):
    model_config = ConfigDict(frozen=True)

    rows: tuple[FollowUpRow, ...] = ()
    issued: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _one_id_per_row(self) -> Self:
        ids = [row.id for row in self.rows]
        if len(set(ids)) != len(ids):
            _refuse("each follow-up row holds one id of its own")
        return self

    def open(self, row_id: str) -> FollowUpRow | None:
        return next((row for row in self.rows if row.id == row_id), None)

    def ids_for(self, count: int) -> list[str]:
        return [f"r{self.issued + offset}" for offset in range(1, count + 1)]

    def replaced_by(self, rows: Sequence[FollowUpRow]) -> FollowUpRows:
        return FollowUpRows(rows=tuple(rows), issued=self.issued + len(rows))

    def without(self, row_id: str) -> FollowUpRows:
        kept = tuple(row for row in self.rows if row.id != row_id)
        return FollowUpRows(rows=kept, issued=self.issued)


class RowOutcome(CamelModel):
    model_config = ConfigDict(frozen=True)

    applied: bool
    row: FollowUpRow
    reason: str | None = None
    count: int | None = None

    @classmethod
    def refused(cls, row: FollowUpRow, reason: str) -> RowOutcome:
        return cls(applied=False, row=row, reason=reason)


class ClickedRow(CamelModel):
    model_config = ConfigDict(frozen=True)

    row_id: str
    message_id: UUID
