from __future__ import annotations

from collections.abc import Collection
from typing import Literal

from pydantic import ConfigDict
from veupathdb.model import CamelModel

from strategist.domain.strategy.named_taxa import NamedTaxon

UnstatedSource = Literal["chosen", "default", "card", "held"]


class StatedSource(CamelModel):
    model_config = ConfigDict(frozen=True)

    words: str
    taxon: NamedTaxon | None = None


class NamedChoice(CamelModel):
    model_config = ConfigDict(frozen=True)

    entries: tuple[str, ...]
    own: StatedSource | Literal["default"]
    reason: str = ""

    def judged_fields(self, bound: Collection[str]) -> dict[str, object]:
        if set(self.entries) <= set(bound):
            return sourced_fields(self.own, "")
        return sourced_fields("chosen", self.reason)


def sourced_fields(
    source: UnstatedSource | StatedSource, basis: str
) -> dict[str, object]:
    match source:
        case StatedSource(words=words, taxon=taxon):
            return {"source": "stated", "basis": words, "taxon": taxon}
        case "chosen" | "default" | "card" | "held":
            return {"source": source, "basis": basis, "taxon": None}
        case _:
            msg = f"{source!r} is no source a value takes outside value_source"
            raise ValueError(msg)
