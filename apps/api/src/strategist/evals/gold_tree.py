"""Reference WDK strategy tree specification for gold readings."""

from __future__ import annotations

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, model_validator
from veupathdb.domain.strategy import CombineOp


class GoldStepSpec(CamelModel):
    """One node of a reference WDK strategy tree."""

    model_config = ConfigDict(frozen=True)

    search_name: str = Field(min_length=1)
    record_type: str | None = None
    parameters: dict[str, str] = Field(default_factory=dict)
    operator: CombineOp | None = None
    primary_input: "GoldStepSpec | None" = None
    secondary_input: "GoldStepSpec | None" = None

    @model_validator(mode="after")
    def _inputs_match_operator(self) -> GoldStepSpec:
        if self.operator is not None and (
            self.primary_input is None or self.secondary_input is None
        ):
            msg = "a combine node requires both primaryInput and secondaryInput"
            raise ValueError(msg)
        if self.secondary_input is not None and (
            self.operator is None or self.primary_input is None
        ):
            msg = "secondaryInput requires an operator and primaryInput"
            raise ValueError(msg)
        return self


GoldStepSpec.model_rebuild()


class GoldReading(CamelModel):
    """One accepted interpretation of a case as a materialized WDK tree."""

    model_config = ConfigDict(frozen=True)

    label: str = ""
    record_type: str = Field(default="transcript", min_length=1)
    tree: GoldStepSpec


__all__ = ["GoldReading", "GoldStepSpec"]
