"""What the assistant asks the researcher: a question, the value it
recommends, and the options it offers, each typed by what answering it binds."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated

from pydantic import Field, model_validator
from veupathdb.model import CamelModel

from strategist.domain.clipped import clipped_text, list_clipped_to, text_clipped_to
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.question_options import (
    TypedOption,
    binding_key,
    options_by_id,
)

_QUESTION_LIMIT = 500
_LABEL_LIMIT = 120
_OPTIONS_LIMIT = 8
_LEAST_OPTIONS = 2


class _Question(CamelModel):
    """What a question asks, the dimension it decides and the value it recommends."""

    question: Annotated[str, Field(min_length=1), text_clipped_to(_QUESTION_LIMIT)]
    dimension: ConstraintKind = ConstraintKind.UNTYPED
    recommended_value: str = ""

    @model_validator(mode="before")
    @classmethod
    def _a_stored_other_dimension_is_untyped(cls, data: object) -> object:
        match data:
            case {"dimension": "other", **rest}:
                return {**rest, "dimension": ConstraintKind.UNTYPED}
            case _:
                return data

    @property
    def decides_a_dimension(self) -> bool:
        """Whether the question names the dimension its answer states.

        A question recorded as bare text carries the default dimension, which
        names nothing.
        """
        return (
            bool(self.recommended_value) or self.dimension is not ConstraintKind.UNTYPED
        )

    def recommendation(self) -> Constraint | None:
        """The recommended value as a constraint, or None when none was offered."""
        if not self.recommended_value:
            return None
        return Constraint(
            kind=self.dimension,
            requested_value=self.recommended_value,
            label=clipped_text(self.question, _LABEL_LIMIT),
            source=ConstraintSource.ASSUMED,
            hard=False,
        )


class OpenQuestion(_Question):
    """A question asked of the user, its typed recommendation and its options.

    ``criterion_id`` is the criterion a framing pass asked about, else empty, and
    ``requirement_ids`` the requirements it names. A pass that asked it binds it.
    """

    options: list[TypedOption] = Field(default_factory=list, max_length=_OPTIONS_LIMIT)
    criterion_id: str = ""
    requirement_ids: list[str] = Field(default_factory=list)
    asked_by_a_pass: bool = False

    @model_validator(mode="after")
    def _offers_a_choice(self) -> OpenQuestion:
        ids: set[str] = set()
        bound: set[tuple[str, ...]] = set()
        kept: list[TypedOption] = []
        for option in self.options:
            key = binding_key(option)
            if option.id not in ids and key not in bound:
                kept.append(option)
            ids.add(option.id)
            bound.add(key)
        self.options = kept if len(kept) >= _LEAST_OPTIONS else []
        return self

    def binds_into(self, spec: OperationalSpec) -> bool:
        left_out = {c.id for c in spec.criteria if c.pending_analysis}
        if not self.options:
            organism = self.dimension is ConstraintKind.ORGANISM
            named = (
                self.asked_by_a_pass
                or bool(self.criterion_id)
                or (organism and bool(self.requirement_ids))
            )
            return named and self.criterion_id not in left_out
        return any(option.binds_into(left_out) for option in self.options)

    def with_options(self, options: Sequence[TypedOption]) -> OpenQuestion:
        return OpenQuestion.model_validate(
            self.model_copy(update={"options": list(options)})
        )


class AskedQuestion(_Question):
    """A question as a model writes it: the labels of the options it offers.

    A label binds no value and is never a requirement, so the typed question
    offers none and is answered in the researcher's words.
    """

    options: Annotated[list[str], list_clipped_to(_OPTIONS_LIMIT)] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def _one_option_is_a_free_text_question(self) -> AskedQuestion:
        if len(options_by_id(self.options)) == 1:
            self.options = []
        return self

    def typed(self) -> OpenQuestion:
        return OpenQuestion(
            question=self.question,
            dimension=self.dimension,
            recommended_value=self.recommended_value,
        )
