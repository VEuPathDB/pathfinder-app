from __future__ import annotations

from enum import StrEnum
from typing import Final, Self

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


def words(
    verb: str,
    one: str,
    noun: str,
    many: str,
    by: tuple[str, ...] | None = None,
    *,
    doing: str = "",
) -> ToolWords:
    return ToolWords(verb=verb, one=one, noun=noun, many=many, by=by, doing=doing)


def audited(*by: str) -> ToolWords:
    return words(
        "Checked", "a gene model", "gene model", "gene models", by=by, doing="Checking"
    )


AUDIT_READ: Final = words(
    "Read", "an audit", "audit", "audits", by=("run_id",), doing="Reading"
)


__all__ = ["AUDIT_READ", "ToolDeclaration", "ToolEffect", "audited", "words"]
