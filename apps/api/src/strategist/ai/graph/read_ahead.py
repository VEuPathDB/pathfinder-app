from __future__ import annotations

from typing import Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, model_validator

from strategist.ai.lead.intent import UserIntent
from strategist.ai.lead.message_reader import ReaderInput
from strategist.domain.modes import TurnRoute


class ReadAhead(CamelModel):
    model_config = ConfigDict(frozen=True)

    route: TurnRoute
    fingerprint: str
    intent: UserIntent | None = None
    refusal: str = ""

    @model_validator(mode="after")
    def _read_or_refused(self) -> Self:
        if (self.intent is None) == (not self.refusal):
            msg = "a reading holds an intent or a refusal"
            raise ValueError(msg)
        return self

    def holds_for(self, read: ReaderInput) -> bool:
        return self.fingerprint == read.fingerprint()


__all__ = ["ReadAhead"]
