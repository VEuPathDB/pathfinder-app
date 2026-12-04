"""Why a step runs what it runs: the controls a separation measured it against,
or the compute an analysis step's document holds."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Annotated, Literal

from assistant_core.platform.pydantic_base import computed
from pydantic import (
    ConfigDict,
    Discriminator,
    Field,
    ValidationInfo,
    field_validator,
)
from veupathdb.model import CamelModel

from strategist.domain.private_inputs import ViewerInputs
from strategist.domain.strategy.analysis_binding import AnalysisBinding

__all__ = [
    "AnalysisRationale",
    "ControlsInforms",
    "ControlsRationale",
    "ControlsSource",
    "StepRationale",
    "names_the_phrase",
    "said_beside",
]


# A paragraph ends at a blank line, and a top-level list item starts a block of
# its own. An indented line or sub-bullet belongs to the item above it.
_BLOCK_BREAK = re.compile(r"\n\s*\n|\n(?= ?(?:[-*+]|\d+\.)\s)")


class AnalysisRationale(CamelModel):
    """Why an analysis step selects its genes: the compute its document holds."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    kind: Literal["analysis"] = "analysis"
    dataset_id: str
    method: str | None = None
    # The method, else the first subset filter.
    term: str
    reason: str
    # The label every surface shows, always derived from the method.
    short: str = Field(default="", validate_default=True)

    @classmethod
    def of(cls, binding: AnalysisBinding) -> AnalysisRationale:
        term = binding.method or next(iter(binding.subset), binding.dataset_id)
        return cls(
            dataset_id=binding.dataset_id,
            method=binding.method,
            term=term,
            reason=binding.words,
        )

    @field_validator("short", mode="after")
    @classmethod
    def _labelled(cls, _given: str, info: ValidationInfo) -> str:
        method = info.data.get("method")
        return "analysis subset" if method is None else f"computed by {method}"

    def line(self) -> str:
        return self.reason

    def considered(self) -> list[str]:
        return []

    def texts(self) -> list[str]:
        """Every text a model or a researcher wrote into this reason."""
        return [self.reason, self.term]

    def for_viewer(self, inputs: ViewerInputs) -> AnalysisRationale | None:
        texts = [self.dataset_id, *self.texts()]
        return None if any(map(inputs.names_account_data, texts)) else self


# Where a separation run found the candidate a criterion runs.
ControlsSource = Literal["thread", "literature", "enrichment", "annotation", "catalog"]
# Which control set the criterion's search returns more of than chance, if either.
ControlsInforms = Literal["recovering", "excluding", "neither"]


class ControlsRationale(CamelModel):
    """Why a criterion runs its search: the controls it separated, as WDK counted them.

    Every count is the criterion's own measured step, never a model's estimate.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    kind: Literal["controls"] = "controls"
    task_id: str
    search_name: str
    source: ControlsSource
    basis: str
    # The reference of a literature candidate, kept when a read of the turn returned it.
    sources: list[str] = Field(default_factory=list)
    informs: ControlsInforms
    recovered: int = Field(ge=0)
    positives: int = Field(ge=0)
    admitted: int = Field(ge=0)
    negatives: int = Field(ge=0)
    result_size: int = Field(ge=0)

    @computed
    def term(self) -> str:
        """The count that decides the choice."""
        if self.informs == "excluding":
            return f"{self.admitted} of {self.negatives} negatives"
        return f"{self.recovered} of {self.positives} positives"

    @computed
    def short(self) -> str:
        """The label every surface shows."""
        return (
            f"recovers {self.recovered} of {self.positives} positives, "
            f"admits {self.admitted} of {self.negatives} negatives"
        )

    def line(self) -> str:
        """The counts, the result size and what the candidate was drawn from."""
        return (
            f"chosen by the controls: {self.short}, {self.result_size:,} genes "
            f"({self.basis})"
        )

    def considered(self) -> list[str]:
        return []

    def texts(self) -> list[str]:
        """Every text a model or a researcher wrote into this reason."""
        return [self.basis, *self.sources]

    def for_viewer(self, inputs: ViewerInputs) -> ControlsRationale | None:
        return None if any(map(inputs.names_account_data, self.texts())) else self

    def redacted(self, redact: Callable[[str], str]) -> ControlsRationale:
        """This reason with every written text redacted. The counts stay."""
        return self.model_copy(
            update={
                "basis": redact(self.basis),
                "sources": [redact(s) for s in self.sources],
            }
        )


StepRationale = Annotated[AnalysisRationale | ControlsRationale, Discriminator("kind")]


def names_the_phrase(prose: str, phrase: str) -> bool:
    """Whether the prose holds the phrase whole, in any case."""
    pattern = rf"(?<!\w){re.escape(phrase)}(?!\w)"
    return re.search(pattern, prose, flags=re.IGNORECASE) is not None


def said_beside(prose: str, name: str, term: str) -> bool:
    """Whether one paragraph or one list item names both the search and the term."""
    return any(
        names_the_phrase(block, name) and names_the_phrase(block, term)
        for block in _BLOCK_BREAK.split(prose)
    )
