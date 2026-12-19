"""What an exported EDA analysis selects, as a criterion of the spec states it."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, assert_never

from pydantic import ConfigDict, Field
from veupathdb.model import CamelModel

from strategist.domain.eda_parts import EdaComparison, EdaEffectDirection


class AnalysisKind(StrEnum):
    """Which bridge plugin reads a step's analysis document.

    The query a step's search runs decides it: the compute plugin applies a
    volcano cut, the subset plugin reads the subset alone, and a query that
    declares the document and never reads it exports no analysis.
    """

    COMPUTE = "compute"
    SUBSET = "subset"
    NONE = "none"


class CutTallies(CamelModel):
    """How many genes a compute tested, and how many each reading of its cut keeps.

    ``retained`` keeps the cut's direction; ``retained_up`` and ``retained_down``
    count both sides at the same cut. ``at_any_effect`` relaxes the effect size
    cut to 0 and ``at_any_significance`` the p-value cut to 1, the other cut and
    the direction held.
    """

    model_config = ConfigDict(frozen=True)

    tested: int
    retained: int
    retained_up: int
    retained_down: int


class SubsetBasis(CamelModel):
    model_config = ConfigDict(frozen=True)

    filter: str
    basis: Literal["study", "card", "stated"]
    picked: str = ""

    def clause(self) -> str:
        match self.basis:
            case "study":
                return f"{self.filter}: the study's own class"
            case "card":
                return f'{self.filter}: picked on a card, "{self.picked}"'
            case "stated":
                return f"{self.filter}: stated by the researcher"
            case _:
                assert_never(self.basis)


class AnalysisBinding(CamelModel):
    """The genes one exported analysis selects, and the document that selects them.

    ``value_entity_id`` and ``value_variable`` name the variable the compute
    measured; a variable id is scoped to its entity.
    ``effect_size_label`` is the unit of the effect size, as the compute named it.
    """

    dataset_id: str
    comparison: EdaComparison | None = None
    method: str | None = None
    value_entity_id: str | None = None
    value_variable: str | None = None
    effect_direction: EdaEffectDirection | None = None
    effect_size_threshold: float | None = None
    effect_size_label: str = ""
    significance_threshold: float | None = None
    use_adjusted_p_value: bool = False
    subset: list[str] = Field(default_factory=list)
    words: str
    # What the export read beside the document: the study's names for the
    # filters and the measured variable, and the counts of the cut.
    shown_subset: list[str] = Field(default_factory=list)
    tallies: CutTallies | None = None
    subset_basis: list[SubsetBasis] = Field(default_factory=list)

    def meaning(self) -> AnalysisBinding:
        """The binding as its document states it, without the document itself,
        the words that name it, what the export read beside it, or what its
        subset rests on."""
        return self.model_copy(
            update={
                "words": "",
                "shown_subset": [],
                "value_variable_name": "",
                "tallies": None,
                "subset_basis": [],
            }
        )

    def unread(self) -> bool:
        """Whether the document holds a filter or a comparison that no read of
        the study or the compute names or counts."""
        return (bool(self.subset) and not self.shown_subset) or (
            self.value_variable is not None and self.tallies is None
        )
