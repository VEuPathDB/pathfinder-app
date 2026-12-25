from __future__ import annotations

from typing import Annotated, Literal

from assistant_core.platform.pydantic_base import computed
from pydantic import ConfigDict, Field, ValidationError, model_validator
from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import CombineOp
from veupathdb.model import CamelModel

from strategist.domain.eda_parts import VolcanoCut
from strategist.domain.shown_name import ShownName
from strategist.domain.strategy.combine_words import combine_words
from strategist.domain.strategy.step_rationale import ControlsRationale
from strategist.domain.strategy.structure_reading import (
    NODE_SHAPES,
    SpareWrapper,
    record_class_at,
    shape_refusal,
)

Weight = Annotated[int | None, Field(exclude_if=lambda weight: weight is None)]

CriterionRole = Literal["seed", "filter", "transform", "exclude"]
ValueSource = Literal["chosen", "card", "held"]


class BoundValue(CamelModel):
    """A bound value, who set it, and what the published sheet says of it.
    ``basis`` is the model's reason or the card's option id; a held value has
    none. No sheet read, no sheet fields."""

    model_config = ConfigDict(frozen=True)

    value: ParamValue
    source: ValueSource
    basis: str = ""
    display_name: ShownName = ""
    # The vocabulary's label of a pick, a filter field or a species code.
    label: str = ""
    # The value is the site's prompt in an empty box: it states nothing.
    placeholder: bool = False
    # The value is the initial value the site publishes for the parameter.
    at_default: bool = False
    # The sheet shows the parameter. A hidden parameter still rides the step.
    visible: bool = True
    # The sheet reads the parameter as a number or a pick of terms.
    number: bool = False
    # The decimal places the sheet's initial value shows, None for no number.
    decimals: int | None = None
    # A filter value in words, each field by the name the sheet shows.
    words: str = ""

    @property
    def unset(self) -> bool:
        """Whether the value states nothing the site does not already send."""
        return self.placeholder or self.at_default


class StructureNode(CamelModel):
    """One node of the stated tree: a criterion's leaf, or a combine."""

    kind: Literal["leaf", "combine"]
    criterion_id: str | None = None
    operator: CombineOp | None = None
    inputs: list[StructureNode] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _a_spare_wrapper_is_its_input(cls, data: object) -> object:
        """A combine of one input combines nothing, so it is that input."""
        try:
            wrapper = SpareWrapper.model_validate(data)
        except ValidationError:
            return data
        return cls.model_validate(wrapper.inputs[0]).model_dump(by_alias=True)

    @model_validator(mode="after")
    def _in_the_shape_of_its_kind(self) -> StructureNode:
        refusal = shape_refusal(
            self.kind,
            named=self.criterion_id is not None,
            operator=self.operator,
            count=len(self.inputs),
        )
        if refusal is not None:
            raise ValueError(refusal)
        return self

    @computed
    def words(self) -> str | None:
        return None if self.operator is None else combine_words(self.operator)

    @property
    def combine_operator(self) -> CombineOp:
        """The operator of a combine."""
        if self.operator is None:
            raise ValueError(NODE_SHAPES[self.kind])
        return self.operator

    @property
    def named_criterion(self) -> str:
        """The criterion a leaf runs."""
        if self.criterion_id is None:
            raise ValueError(NODE_SHAPES[self.kind])
        return self.criterion_id


class SpecStructure(CamelModel):
    root: StructureNode


class AnalysisCut(CamelModel):
    model_config = ConfigDict(frozen=True)

    volcano: VolcanoCut | None = None
    analysis_id: str
    step_digest: str


class Criterion(CamelModel):
    id: str
    text: str
    search_name: str = ""
    # The search's name on the site, which is what its step is titled.
    search_display_name: str | None = None
    # The record type the site lists the search under.
    record_class: str | None = None
    role: CriterionRole = "filter"
    # The parameter WDK marks as the search's organism, None when it marks none.
    organism_param: str | None = None
    radio_pairs: dict[str, str] = Field(default_factory=dict)
    resolved_params: dict[str, BoundValue] = Field(default_factory=dict)
    # The controls a separation measured the criterion's search against.
    rationale: ControlsRationale | None = None
    weight: Weight = None
    analysis_cut: AnalysisCut | None = None

    @property
    def bound(self) -> bool:
        return bool(self.search_name)

    @property
    def param_values(self) -> dict[str, ParamValue]:
        """The bound values, without who set them."""
        return {name: bound.value for name, bound in self.resolved_params.items()}


class OperationalSpec(CamelModel):
    goal: str = ""
    criteria: list[Criterion] = Field(default_factory=list)
    structure: SpecStructure | None = None

    @model_validator(mode="after")
    def _one_criterion_per_id(self) -> OperationalSpec:
        """A criterion id addresses one criterion, and one step once it is built."""
        ids = [c.id for c in self.criteria]
        repeated = sorted({cid for cid in ids if ids.count(cid) > 1})
        if repeated:
            msg = f"the spec names criteria {repeated} more than once"
            raise ValueError(msg)
        return self

    @property
    def record_type(self) -> str | None:
        roots = (
            [self.structure.root]
            if self.structure is not None
            else [StructureNode(kind="leaf", criterion_id=c.id) for c in self.criteria]
        )
        return record_class_at(roots, {c.id: c.record_class for c in self.criteria})

    @property
    def ready_to_build(self) -> bool:
        """Whether every criterion is bound and a structure places them."""
        return (
            self.structure is not None
            and bool(self.criteria)
            and all(c.bound for c in self.criteria)
        )
