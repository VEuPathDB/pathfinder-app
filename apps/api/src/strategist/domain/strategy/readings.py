"""A reading of a free-text or range value that a question offers, and the
reading the researcher accepted for a criterion."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import (
    ParamKind,
)
from veupathdb.model import CamelModel

_READING_LIMIT = 90
_LABEL_LIMIT = 120
_CAVEAT_LIMIT = 300
READABLE_KINDS: frozenset[ParamKind] = frozenset(
    {"string", "number", "number-range", "date", "date-range", "timestamp"}
)


def why_no_readings(
    kind: ParamKind, *, listed: bool, pasted: bool, open_beside: str
) -> str:
    if kind not in READABLE_KINDS:
        return f"takes {kind}; only a free-text or range parameter takes readings"
    if listed or pasted:
        return "takes a value the researcher picks or pastes, which has no reading"
    if open_beside:
        return f"bind the rest of {open_beside} before its readings"
    return ""


class ReadingChooser(StrEnum):
    ASSISTANT = "assistant"


class ReadValues(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["read_values"] = "read_values"
    criterion_id: str
    params: dict[str, str] = Field(min_length=1)
    reading: str = Field(min_length=1, max_length=_LABEL_LIMIT)
    caveat: str = Field(default="", max_length=_CAVEAT_LIMIT)
    replaces: list[str] = Field(default_factory=list)
    names_no_requirement: bool = False

    def accepted(self, chosen_by: ReadingChooser) -> AcceptedReading:
        return AcceptedReading(
            reading=self.reading,
            chosen_by=chosen_by,
            caveat=self.caveat,
            params=self.params,
            replaces=self.replaces,
            names_no_requirement=self.names_no_requirement,
        )


class AcceptedReading(CamelModel):
    model_config = ConfigDict(frozen=True)

    reading: str = Field(min_length=1, max_length=_LABEL_LIMIT)
    caveat: str = Field(default="", max_length=_CAVEAT_LIMIT)
    params: dict[str, str] = Field(min_length=1)
    replaces: list[str] = Field(default_factory=list)
    names_no_requirement: bool = False
    chosen_by: ReadingChooser = ReadingChooser.ASSISTANT
