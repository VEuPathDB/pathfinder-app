"""One bound value of a step as the facts part shows it."""

from __future__ import annotations

from collections.abc import Callable

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field, ValidationInfo, field_validator

from strategist.domain.named_value import name_joint
from strategist.domain.strategy.operational_spec import ValueSource


class ParameterFact(CamelModel):
    """One bound value of a step and who set it. ``name`` is the wire name the
    facts part does not show; ``notes`` are a value's measurement or pick
    clauses."""

    model_config = ConfigDict(frozen=True)

    name: str
    display_name: str
    value: str
    label: str = ""
    source: ValueSource
    notes: list[str] = Field(default_factory=list)
    picks: int = 1
    expression: str = ""

    @field_validator("label", mode="after")
    @classmethod
    def _a_label_adds_to_the_value(cls, label: str, info: ValidationInfo) -> str:
        """A label that repeats the value names nothing more."""
        return "" if label == info.data.get("value") else label

    def shown(self) -> str:
        """The value with its label."""
        return f"{self.value} ({self.label})" if self.label else self.value

    @computed
    def name_joint(self) -> str:
        return name_joint(self.display_name)

    def lines(self) -> list[str]:
        return [f"{self.name_joint}{self.shown()}", *self.notes]

    def redacted(self, redact: Callable[[str], str]) -> ParameterFact:
        return self.model_copy(
            update={
                "value": redact(self.value),
                "label": redact(self.label),
                "notes": [redact(note) for note in self.notes],
                "expression": redact(self.expression),
            }
        )
