"""What the assistant asks the researcher: a question and the options it
offers, each typed by what answering it binds."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, model_validator
from veupathdb.model import CamelModel

from strategist.domain.clipped import text_clipped_to
from strategist.domain.strategy.question_options import TypedOption, binding_key

_QUESTION_LIMIT = 500
_OPTIONS_LIMIT = 8
_LEAST_OPTIONS = 2


class OpenQuestion(CamelModel):
    """A question asked of the user, and its options."""

    question: Annotated[str, Field(min_length=1), text_clipped_to(_QUESTION_LIMIT)]
    options: list[TypedOption] = Field(default_factory=list, max_length=_OPTIONS_LIMIT)

    @model_validator(mode="after")
    def _offers_a_choice(self) -> OpenQuestion:
        ids: set[str] = set()
        bound: set[str] = set()
        kept: list[TypedOption] = []
        for option in self.options:
            key = binding_key(option)
            if option.id not in ids and key not in bound:
                kept.append(option)
            ids.add(option.id)
            bound.add(key)
        self.options = kept if len(kept) >= _LEAST_OPTIONS else []
        return self
