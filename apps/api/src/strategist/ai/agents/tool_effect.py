from __future__ import annotations

from enum import StrEnum
from typing import Final, Self, TypedDict, Unpack

from pydantic import BaseModel, ConfigDict, model_validator

from strategist.domain.work_lines import CallRole, ToolWords


class ToolEffect(StrEnum):
    READS = "reads"
    WATCHES = "watches"
    SEARCHES = "searches"
    WRITES = "writes"
    BUILDS = "builds"
    ASKS = "asks"

    @property
    def role(self) -> CallRole:
        match self:
            case ToolEffect.READS | ToolEffect.WATCHES:
                return "lookup"
            case ToolEffect.ASKS:
                return "ask"
            case _:
                return "action"


class ToolDeclaration(BaseModel):
    model_config = ConfigDict(frozen=True)

    effect: ToolEffect
    words: ToolWords

    @model_validator(mode="after")
    def _an_action_says_what_it_is_doing(self) -> Self:
        if self.effect.role != "ask" and not self.words.doing:
            msg = f"an action says what it is doing, as {self.words.verb!r} says it did"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _a_tool_names_its_base_form(self) -> Self:
        if not self.words.base:
            msg = f"a tool names its base form, as {self.words.verb!r} says it did"
            raise ValueError(msg)
        return self


class _Forms(TypedDict, total=False):
    doing: str
    base: str
    named_by: str


def words(
    verb: str,
    one: str,
    noun: str,
    many: str,
    by: tuple[str, ...] | None = None,
    **forms: Unpack[_Forms],
) -> ToolWords:
    return ToolWords(verb=verb, one=one, noun=noun, many=many, by=by, **forms)


def audited(*by: str) -> ToolWords:
    return words(
        "Checked",
        "a gene model",
        "gene model",
        "gene models",
        by=by,
        doing="Checking",
        base="Check",
        named_by=by[0],
    )


AUDIT_READ: Final = words(
    "Read", "an audit", "audit", "audits", by=("run_id",), doing="Reading", base="Read"
)


__all__ = ["AUDIT_READ", "ToolDeclaration", "ToolEffect", "audited", "words"]
