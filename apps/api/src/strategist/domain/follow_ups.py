from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import (
    AfterValidator,
    ConfigDict,
    Field,
    JsonValue,
    OnErrorOmit,
    StringConstraints,
    model_validator,
)
from veupathdb.domain.strategy import CombineOp, StrategyStep

from strategist.domain.modes import TurnRoute
from strategist.domain.named_value import named_value
from strategist.domain.reply_note import as_typed
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.domain.strategy.reading_plan import OfferedReading, OntoStrategy
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.value_binding import plain_value

type RowKind = Literal[
    "add_step",
    "replace_step",
    "remove_step",
    "change_value",
    "finish",
    "build",
    "ask",
]

FINISH_LABEL: Final = "Finish the rest with your best guesses"
BUILD_OPENING: Final = "Build a strategy from this: "
BUILD_ONTO_OPENING: Final = "Build onto this strategy: "
FOLLOW_UPS_PART: Final = "data-follow-ups"
STALE: Final = "stale"
SITE_NOT_READ: Final = "site_not_read"
ANALYSIS_CHANGED: Final = "the open analysis changed after the row was offered"
ANALYSIS_UNREADABLE: Final = (
    "the analysis the row was offered from can no longer be read"
)
ROWS_AT_MOST: Final = 4

type Question = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=160),
    AfterValidator(as_typed),
]

_OPENING_OF: Final[dict[CombineOp, str]] = {
    CombineOp.INTERSECT: "Keep those ",
    CombineOp.UNION: "Add ",
    CombineOp.MINUS: "Remove those ",
}
type ChangeKind = Literal["replace_step", "remove_step", "change_value"]

_VERB_OF: Final[dict[str, str]] = {
    "replace_step": "Replace ",
    "remove_step": "Drop ",
    "change_value": "Set ",
}


def _build_opening(operator: CombineOp | None) -> str:
    return BUILD_OPENING if operator is None else BUILD_ONTO_OPENING


def _refuse(message: str) -> None:
    raise ValueError(message)


class ValueWords(CamelModel):
    model_config = ConfigDict(frozen=True)

    parameter: str
    value: str


def value_words(bound: Mapping[str, BoundValue]) -> list[ValueWords]:
    return [
        ValueWords(
            parameter=value.display_name or name,
            value=value.words or value.label or plain_value(value.value),
        )
        for name, value in bound.items()
    ]


def change_words(
    kind: ChangeKind,
    *,
    target: str,
    search: str = "",
    values: Sequence[ValueWords] = (),
) -> str:
    match kind:
        case "remove_step":
            return f"Drop {target}"
        case "replace_step":
            settings = ", ".join(named_value(v.parameter, v.value) for v in values)
            return f"Replace {target} with {search}" + (
                f" ({settings})" if settings else ""
            )
        case "change_value":
            changes = ", ".join(f"{v.parameter} to {v.value}" for v in values)
            return f"Set {changes} on {target}"


def joined_count(operator: CombineOp, *, root: int, search: int, held: int) -> int:
    match operator:
        case CombineOp.INTERSECT:
            return held
        case CombineOp.MINUS:
            return root - held
        case CombineOp.UNION:
            return root + search - held
        case _:
            msg = "a row joins by INTERSECT, UNION or MINUS"
            raise ValueError(msg)


class FollowUpRow(CamelModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str = Field(min_length=1)
    kind: RowKind
    search_name: str | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    operator: CombineOp | None = None
    target_step_id: str | None = None
    action_words: str | None = None
    count: int | None = Field(default=None, ge=0)
    target_revision: str | None = None
    reading: str | None = None
    step_name: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _holds_what_its_kind_applies(self) -> Self:
        if self.kind in _VERB_OF:
            self._names_its_change()
        if self.step_name is not None and self.kind != "change_value":
            _refuse("only a change_value row renames its step")
        match self.kind:
            case "add_step":
                self._joins_by_a_set_operator()
            case "replace_step" if self.search_name is None:
                _refuse("a replace_step row names its search")
            case "change_value" if not self.parameters:
                _refuse("a change_value row names a value")
            case "finish" if self.label != FINISH_LABEL:
                _refuse(f"a finish row says {FINISH_LABEL!r}")
            case "build":
                self._builds_a_reading()
            case "ask" if self.count is not None:
                _refuse("a question row carries no count")
            case _:
                pass
        self._check_opening()
        return self

    def _check_opening(self) -> None:
        if self.kind == "add_step":
            return
        opening = self.opening()
        if not self.label.startswith(opening):
            _refuse(f"this {self.kind} row starts with {opening!r}")

    def _names_its_change(self) -> None:
        if None in (self.target_step_id, self.action_words, self.target_revision):
            _refuse(
                f"a {self.kind} row names its target step, its action words "
                "and its revision"
            )
        elif not (self.action_words or "").startswith(_VERB_OF[self.kind]):
            _refuse(
                f"a {self.kind} row's action words open with {_VERB_OF[self.kind]!r}"
            )

    def _builds_a_reading(self) -> None:
        if self.reading is None:
            _refuse("a build row names the reading it builds")
        elif self.operator not in (None, *_OPENING_OF):
            _refuse("a build row joins the strategy by INTERSECT, UNION or MINUS")
        elif self.operator is not None and None in (
            self.target_step_id,
            self.target_revision,
        ):
            _refuse("a build row onto the strategy names the root step and revision")

    def _joins_by_a_set_operator(self) -> None:
        if self.search_name is None or self.operator is None:
            _refuse("an add_step row names its search and its operator")
        elif self.operator not in _OPENING_OF:
            _refuse("an add_step row joins by INTERSECT, UNION or MINUS")

    def opening(self) -> str:
        operator = self.operator
        match self.kind:
            case "finish":
                return FINISH_LABEL
            case "build":
                return _build_opening(operator)
            case _:
                return ""

    @property
    def route(self) -> TurnRoute:
        return "build"

    def stale_against(self, steps: dict[str, StrategyStep]) -> bool:
        if self.target_step_id is None:
            return False
        return self.target_revision != step_revision(steps, self.target_step_id)

    def stale_onto(self, steps: dict[str, StrategyStep], root_id: str | None) -> bool:
        return root_id != self.target_step_id or self.stale_against(steps)


def _build_row(row_id: str, reading: OfferedReading) -> FollowUpRow:
    onto: OntoStrategy | None = reading.onto
    operator = None if onto is None else onto.operator
    return FollowUpRow(
        id=row_id,
        label=f"{_build_opening(operator)}{reading.label}",
        kind="build",
        reading=reading.label,
        count=reading.gene_count,
        operator=operator,
        target_step_id=None if onto is None else onto.root_step_id,
        target_revision=None if onto is None else onto.root_revision,
    )


class FollowUpRows(CamelModel):
    model_config = ConfigDict(frozen=True)

    rows: tuple[OnErrorOmit[FollowUpRow], ...] = ()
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

    def explore_offer(
        self, readings: Sequence[OfferedReading], questions: Sequence[str]
    ) -> RowOffer:
        built = tuple(
            _build_row(row_id, reading)
            for row_id, reading in zip(
                self.ids_for(len(readings)), readings, strict=True
            )
        )
        return RowOffer(built=built, questions=tuple(questions))

    def _ask_rows(
        self, questions: Sequence[str], *, offset: int = 0
    ) -> list[FollowUpRow]:
        ids = self.ids_for(offset + len(questions))[offset:]
        return [
            FollowUpRow(id=row_id, label=question, kind="ask")
            for row_id, question in zip(ids, questions, strict=True)
        ]

    def offered(self, offer: RowOffer) -> FollowUpRows:
        asked = self._ask_rows(offer.questions, offset=len(offer.built))
        return self.replaced_by([*offer.built, *asked])

    def appending_questions(self, questions: Sequence[str]) -> FollowUpRows:
        """Append ask rows up to ROWS_AT_MOST without replacing existing rows."""
        room = max(ROWS_AT_MOST - len(self.rows), 0)
        take = tuple(questions)[:room]
        if not take:
            return self
        asked = self._ask_rows(take)
        return FollowUpRows(rows=(*self.rows, *asked), issued=self.issued + len(asked))

    def without(self, row_id: str) -> FollowUpRows:
        kept = tuple(row for row in self.rows if row.id != row_id)
        return FollowUpRows(rows=kept, issued=self.issued)


class RowOffer(CamelModel):
    model_config = ConfigDict(frozen=True)

    built: tuple[FollowUpRow, ...] = ()
    questions: tuple[Question, ...] = ()

    @model_validator(mode="after")
    def _at_most_four_rows(self) -> Self:
        total = len(self.built) + len(self.questions)
        if total > ROWS_AT_MOST:
            _refuse(
                f"a reply ends on at most {ROWS_AT_MOST} rows, questions included; "
                f"this offer holds {total}"
            )
        return self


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


FOCUSED_STEPS_PART: Final = "data-focused-steps"


class FocusedStepBadge(CamelModel):
    """Display badge for one step selected in the strategy rail."""

    model_config = ConfigDict(frozen=True)

    step_id: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=300)
    subtree_count: int = Field(default=1, ge=1)


class FocusedStepsPayload(CamelModel):
    """Stream part carried on user messages sent with focused strategy steps."""

    model_config = ConfigDict(frozen=True)

    steps: tuple[FocusedStepBadge, ...] = ()


class FocusedStep(CamelModel):
    """One or more steps selected in the strategy rail when submitting a turn."""

    model_config = ConfigDict(frozen=True)

    step_id: str | None = None
    step_ids: tuple[str, ...] = ()
    message_id: UUID

    @property
    def all_step_ids(self) -> tuple[str, ...]:
        """Ordered unique selected step IDs, honoring legacy single-id checkpoints."""
        if self.step_ids:
            return self.step_ids
        return (self.step_id,) if self.step_id else ()
