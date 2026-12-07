from __future__ import annotations

from enum import StrEnum
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, model_validator

from strategist.domain.work_lines import ToolWords


class ToolEffect(StrEnum):
    READS = "reads"
    WATCHES = "watches"
    SEARCHES = "searches"
    WRITES = "writes"
    BUILDS = "builds"
    ASKS = "asks"

    @property
    def reads(self) -> bool:
        return self in (ToolEffect.READS, ToolEffect.WATCHES)

    @property
    def draws_a_line(self) -> bool:
        return self != ToolEffect.ASKS


class ToolDeclaration(BaseModel):
    model_config = ConfigDict(frozen=True)

    effect: ToolEffect
    words: ToolWords
    reference: bool = False

    @model_validator(mode="after")
    def _a_reference_is_a_read(self) -> Self:
        if self.reference and not self.effect.reads:
            msg = f"a reference is a read, as {self.words.verb!r} is not"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _an_action_says_what_it_is_doing(self) -> Self:
        if self.effect.draws_a_line and not self.words.doing:
            msg = f"an action says what it is doing, as {self.words.verb!r} says it did"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _a_tool_names_its_base_form(self) -> Self:
        if not self.words.base:
            msg = f"a tool names its base form, as {self.words.verb!r} says it did"
            raise ValueError(msg)
        return self


def audited(named_by: str) -> ToolWords:
    return ToolWords(
        verb="Checked",
        one="a gene model",
        doing="Checking",
        base="Check",
        named_by=named_by,
    )


AUDIT_READ: Final = ToolWords(verb="Read", one="an audit", doing="Reading", base="Read")


__all__ = ["AUDIT_READ", "ToolDeclaration", "ToolEffect", "audited"]
