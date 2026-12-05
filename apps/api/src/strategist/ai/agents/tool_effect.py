from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict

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


def words(
    verb: str, one: str, noun: str, many: str, by: tuple[str, ...] | None = None
) -> ToolWords:
    return ToolWords(verb=verb, one=one, noun=noun, many=many, by=by)


AUDITED: Final = words("Checked", "a gene model", "gene model", "gene models")
AUDIT_READ: Final = words("Read", "an audit", "audit", "audits", by=("run_id",))


__all__ = ["AUDITED", "AUDIT_READ", "ToolDeclaration", "ToolEffect", "words"]
