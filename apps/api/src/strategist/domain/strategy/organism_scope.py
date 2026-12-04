"""The organism a bound criterion runs on, read from the parameter its search
marks as the organism, or from the dataset of a search that marks none."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field
from veupathdb.domain.strategy import StrategyStepNode, extract_output_organisms

from strategist.domain.strategy.words import words_of


class SiteTaxa(BaseModel):
    model_config = ConfigDict(frozen=True)

    under: Mapping[str, frozenset[str]] = Field(default_factory=dict)
    listed: frozenset[str] | None = None

    def below(self, entry: str) -> frozenset[str]:
        return self.under.get(entry, frozenset({entry}))

    def places(self, entry: str) -> bool:
        return self.listed is None or entry in self.under or entry in self.listed


NAMES_ONLY = SiteTaxa()


class SelectedOrganisms(BaseModel):
    model_config = ConfigDict(frozen=True)

    entries: frozenset[str]
    taxa: SiteTaxa

    @property
    def organisms(self) -> frozenset[str]:
        return frozenset(
            organism for entry in self.entries for organism in self.taxa.below(entry)
        )

    @property
    def unplaced(self) -> frozenset[str]:
        return frozenset(e for e in self.entries if not self.taxa.places(e))

    def meets(self, other: SelectedOrganisms) -> bool:
        return not self.organisms.isdisjoint(other.organisms)

    def holds(self, organism: str) -> bool:
        named = words_of(organism)
        return any(words_of(selected) == named for selected in self.organisms)

    def names(self, entry: str) -> bool:
        return all(self.holds(organism) for organism in self.taxa.below(entry))


def output_organisms(
    step: StrategyStepNode,
    organism_params: Mapping[str, str],
    dataset_organisms: Mapping[str, frozenset[str]],
) -> set[str] | None:
    """The organism scope of the output of the step, or None when it is unknown."""
    return extract_output_organisms(step, organism_params, dataset_organisms)
