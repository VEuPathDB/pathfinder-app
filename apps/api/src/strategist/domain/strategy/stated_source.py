from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import ConfigDict
from veupathdb.model import CamelModel

from strategist.domain.strategy.named_taxa import NamedTaxon

UnstatedSource = Literal["chosen", "default", "card", "held"]


class StatedSource(CamelModel):
    model_config = ConfigDict(frozen=True)

    words: str
    taxon: NamedTaxon | None = None


def inside(words: Sequence[str], phrase: Sequence[str]) -> bool:
    size = len(words)
    return any(
        list(phrase[k : k + size]) == list(words) for k in range(len(phrase) - size + 1)
    )


class NamedEntry(CamelModel):
    model_config = ConfigDict(frozen=True)

    value: str
    words: tuple[str, ...]


class SpecWords(CamelModel):
    model_config = ConfigDict(frozen=True)

    terms: frozenset[str]
    stated: tuple[tuple[str, ...], ...]

    def account_for(self, entry: NamedEntry) -> bool:
        return entry.value in self.terms or any(
            inside(entry.words, said) for said in self.stated
        )


class NamedChoice(CamelModel):
    model_config = ConfigDict(frozen=True)

    entries: tuple[NamedEntry, ...]
    own: StatedSource | Literal["default"]
    reason: str = ""

    def judged_fields(self, spec: SpecWords) -> dict[str, object]:
        if all(spec.account_for(entry) for entry in self.entries):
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
