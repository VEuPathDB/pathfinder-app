from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Literal

from pydantic import ConfigDict, Field, ValidationError, model_validator
from pydantic.json_schema import SkipJsonSchema
from veupathdb.domain.parameters import (
    ParamKind,
    ParamValue,
    UnboundParameter,
    value_kind,
)
from veupathdb.domain.strategy import ColocationParams, CombineOp
from veupathdb.model import CamelModel

from strategist.domain.shown_name import ShownName
from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.constraints import Constraint, Statistic
from strategist.domain.strategy.genome_group import GenomeGroup
from strategist.domain.strategy.measurement_kinds import (
    TAKEN_FROM_A_READ,
    MeasurementKind,
)
from strategist.domain.strategy.named_taxa import NamedTaxon
from strategist.domain.strategy.number_precision import rounded_number
from strategist.domain.strategy.operator_reads import OperatorReading
from strategist.domain.strategy.ranking import Weight
from strategist.domain.strategy.readings import AcceptedReading, why_no_readings
from strategist.domain.strategy.saved_strategy_ref import SavedStrategyRef
from strategist.domain.strategy.stated_source import (
    NamedChoice,
    StatedSource,
    UnstatedSource,
    sourced_fields,
)
from strategist.domain.strategy.step_rationale import (
    AnalysisRationale,
    ChosenRationale,
    StepRationale,
)
from strategist.domain.strategy.structure_reading import (
    NODE_SHAPES,
    SpareWrapper,
    record_class_at,
    shape_refusal,
)

CriterionRole = Literal["seed", "filter", "transform", "exclude"]


class OpenSlot(UnboundParameter):
    """An unbound parameter, and the criterion of this spec that holds it.

    ``criterion_id`` is empty while the slot names a parameter alone, and holds
    the criterion once the slot is attached to one. ``param_kind`` is the kind
    of value the parameter takes, as its sheet gives it.
    """

    criterion_id: str = ""
    param_kind: ParamKind = "string"
    pasted: bool = False


ValueSource = Literal["stated", "chosen", "default", "card", "held"]


class BoundValue(CamelModel):
    """A bound value, who set it, and what the published sheet says of it.
    ``basis`` is the request's words, the model's reason or the card's option
    id; a default and a held value have none. No sheet read, no sheet fields."""

    model_config = ConfigDict(frozen=True)

    value: ParamValue
    source: ValueSource
    basis: str = ""
    # The option criterion a fold carried this value from, empty otherwise.
    carried_from: str = ""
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
    # The taxon a message names whose organisms the pick takes, else None.
    taxon: NamedTaxon | None = None
    # A filter value in words, each field by the name the sheet shows.
    words: str = ""
    published_min: float | None = None
    published_max: float | None = None
    choice: NamedChoice | None = None

    @property
    def unset(self) -> bool:
        """Whether the value states nothing the site does not already send."""
        return self.placeholder or self.at_default

    def rounded(self) -> str | None:
        """The value at its sheet's precision; None for a word or a stated value."""
        if not self.number or self.source == "stated":
            return None
        return rounded_number(self.value.to_wire(), self.decimals)

    def carried(self, criterion_id: str) -> BoundValue:
        """The value as a fold carries it from the option criterion."""
        return self.model_copy(update={"carried_from": criterion_id})

    def sourced(
        self, source: UnstatedSource | StatedSource, basis: str = ""
    ) -> BoundValue:
        """The value with who set it decided, and the words that decided it."""
        return self.model_copy(update={**sourced_fields(source, basis), "choice": None})

    def judged(self, stated: frozenset[str]) -> BoundValue:
        if self.choice is None:
            return self
        return self.model_copy(update=self.choice.judged_fields(stated))


class Measurement(CamelModel):
    """A count the site returned for another reading of one bound value, a
    label, the options a pick did not take, or why the value has no reading.

    ``reading`` is that other reading as the reply may show it, or for
    ``not_measurable`` the reason. ``count`` is None for a reading the site
    answers as words and for a reading whose count did not arrive.
    ``unchosen`` lists the labels of the options not taken while the
    vocabulary is small enough to list; ``unchosen_count`` counts them always.
    """

    model_config = ConfigDict(frozen=True)

    kind: MeasurementKind
    param: str
    count: int | None = None
    label: str = ""
    reading: str = ""
    unchosen: list[str] = Field(default_factory=list)
    unchosen_count: int = 0

    @model_validator(mode="after")
    def _a_pick_from_a_read_states_its_count(self) -> Measurement:
        if self.kind in TAKEN_FROM_A_READ and self.count is None:
            msg = f"a {self.kind} measurement states how many entries the pick took"
            raise ValueError(msg)
        return self


class ParameterAlternatives(CamelModel):
    """A vocabulary parameter of a binding, and the values it did not take."""

    param_name: str
    bound: list[str]
    option_count: int
    # Empty when the vocabulary is too large to list, or when a bound term
    # stands for options it is not listed among.
    other_options: list[str] = Field(default_factory=list)


class DroppedCriterion(CamelModel):
    """A criterion with no realizable WDK search. It is surfaced, never dropped."""

    text: str
    reason: str
    # The EDA dataset a drop recorded before a criterion could wait for its
    # analysis. The turn entry restates it as such a criterion.
    eda_dataset_id: str | None = None
    # The requirements the dropped criterion linked, which stay open. Each is
    # a gap while no criterion of the spec links it.
    requirements: list[Constraint] = Field(default_factory=list)


class UnexpressedText(CamelModel):
    """A requirement a drop holds open that no criterion of the spec links."""

    model_config = ConfigDict(frozen=True)

    word: str
    stated_in: str
    why: str
    requirement: Constraint


class StructureNode(CamelModel):
    """One node of the stated tree.

    A copy restates the subtree it holds, which the tree states elsewhere, and
    is stated as criteria of its own before anything builds it.
    """

    kind: Literal["leaf", "combine", "transform", "copy"]
    criterion_id: str | None = None
    operator: CombineOp | None = None
    colocation_params: ColocationParams | None = None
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
            colocated=self.colocation_params is not None,
            count=len(self.inputs),
        )
        if refusal is not None:
            raise ValueError(refusal)
        return self

    def region(self, held: ColocationParams | None = None) -> ColocationParams | None:
        if self.operator is not CombineOp.COLOCATE:
            return None
        return self.colocation_params or held or ColocationParams()

    @property
    def combine_operator(self) -> CombineOp:
        """The operator of a combine. Only a copy that skips validation has none."""
        if self.operator is None:
            raise ValueError(NODE_SHAPES[self.kind])
        return self.operator

    @property
    def named_criterion(self) -> str:
        """The criterion a leaf or a transform runs."""
        if self.criterion_id is None:
            raise ValueError(NODE_SHAPES[self.kind])
        return self.criterion_id


class SpecStructure(CamelModel):
    root: StructureNode


def criteria_under(node: StructureNode) -> frozenset[str]:
    """The criteria this subtree names; a combine and a copy name none of their own."""
    own = frozenset({node.criterion_id}) if node.criterion_id else frozenset[str]()
    return own.union(*(criteria_under(child) for child in node.inputs))


def combine_nodes(node: StructureNode) -> Iterator[StructureNode]:
    if node.kind == "combine":
        yield node
    for child in node.inputs:
        yield from combine_nodes(child)


class RequirementLink(CamelModel):
    model_config = ConfigDict(frozen=True)

    requirement: str
    param: str | None = None
    result_size: bool = False
    statistic: Statistic = "unspecified"

    @model_validator(mode="after")
    def _a_result_size_names_no_parameter(self) -> RequirementLink:
        if self.result_size and self.param is not None:
            msg = "a link to the result size names no parameter"
            raise ValueError(msg)
        return self


class Criterion(CamelModel):
    id: str
    text: str
    answers: list[RequirementLink] = Field(default_factory=list)
    search_name: str = ""
    # The search's name on the site, which is what its step is titled.
    search_display_name: str | None = None
    # Set instead of ``search_name`` when the criterion reuses a saved strategy.
    saved_strategy_ref: SavedStrategyRef | None = None
    # The record type the site lists the search under, or the saved strategy's.
    record_class: str | None = None
    role: CriterionRole = "filter"
    # The parameter WDK marks as the search's organism, None when it marks none.
    organism_param: str | None = None
    radio_pairs: dict[str, str] = Field(default_factory=dict)
    # The organisms of the one dataset the search runs on, read when it binds.
    # Empty when no one dataset of the site names the search.
    dataset_organisms: list[str] = Field(default_factory=list)
    resolved_params: dict[str, BoundValue] = Field(default_factory=dict)
    # The name the site shows each bound parameter by, read when it binds.
    param_display_names: dict[str, ShownName] = Field(default_factory=dict)
    # The counts the site returned for other readings of the bound values.
    measurements: list[Measurement] = Field(default_factory=list)
    open_params: list[OpenSlot] = Field(default_factory=list)
    confidence: float = 0.0
    # The choices inside a criterion that matches no record. Empty otherwise.
    alternatives: list[ParameterAlternatives] = Field(default_factory=list)
    # The records the binding matched when it was bound. None when no count
    # arrived, and whenever a value changes after the count.
    result_count: int | None = None
    # The exported analysis this criterion is, once the EDA tools bound it.
    analysis: AnalysisBinding | None = None
    # The dataset whose analysis workflow realizes this criterion, while it waits.
    needs_analysis_on: str | None = None
    # Why the criterion runs its search: FRAME's choice when it binds it, or
    # the controls a separation measured it against.
    rationale: ChosenRationale | None = None
    # Words of the text that narrow it and that no search the binding pass read
    # can state. Each is reported unmet until a search states it.
    accepted_reading: AcceptedReading | None = None
    genome_group: GenomeGroup | None = None
    required_genomes_name: str = ""
    absence_of: str = ""
    weight: Weight = None
    carried: bool = False

    @property
    def node_kind(self) -> Literal["leaf", "transform"]:
        return "transform" if self.role == "transform" else "leaf"

    @property
    def unread_text(self) -> str:
        group = self.genome_group
        return self.text if group is None else group.unstated_in(self.text)

    @property
    def bound(self) -> bool:
        return bool(self.search_name) or self.saved_strategy_ref is not None

    def links(self, requirement_id: str) -> bool:
        return any(link.requirement == requirement_id for link in self.answers)

    @property
    def held_reading(self) -> AcceptedReading | None:
        held = self.accepted_reading
        return None if held is None or held.unbound(self.param_values) else held

    @property
    def pending_analysis(self) -> bool:
        """Whether the criterion waits for the analysis workflow to realize it."""
        return self.needs_analysis_on is not None

    @property
    def param_values(self) -> dict[str, ParamValue]:
        """The bound values, without who set them."""
        return {name: bound.value for name, bound in self.resolved_params.items()}

    @property
    def shown_values(self) -> dict[str, BoundValue]:
        """The bound values whose parameter the site shows, by parameter name."""
        return {
            name: bound for name, bound in self.resolved_params.items() if bound.visible
        }

    def set_by(self, source: ValueSource) -> dict[str, BoundValue]:
        """The bound values this source set, by parameter name."""
        return {
            name: bound
            for name, bound in self.resolved_params.items()
            if bound.source == source
        }

    def display_name_of(self, param: str) -> str:
        """The name the site shows the parameter by, else the parameter's own."""
        held = self.resolved_params.get(param)
        shown = "" if held is None else held.display_name
        return shown or self.param_display_names.get(param) or param

    def kind_of(self, param: str) -> ParamKind:
        held = self.resolved_params.get(param)
        kind = value_kind(held.value) if held is not None else None
        if kind is not None:
            return kind
        kinds: dict[str, ParamKind] = {
            s.param_name: s.param_kind for s in self.open_params
        }
        text: ParamKind = "string"
        return kinds.get(param, text)

    def why_no_readings(self, param: str) -> str:
        slot = next((s for s in self.open_params if s.param_name == param), None)
        beside = any(s.param_name != param for s in self.open_params)
        return why_no_readings(
            self.kind_of(param),
            listed=slot is not None and bool(slot.options),
            pasted=slot is not None and slot.pasted,
            open_beside=self.id if beside else "",
        )

    def defaulted(self) -> list[str]:
        """The params holding the site default, sorted by name."""
        return sorted(self.set_by("default"))

    @property
    def step_parameters(self) -> dict[str, ParamValue]:
        """The parameters the criterion's step carries."""
        if self.analysis is not None:
            return dict(self.analysis.step_parameters)
        return self.param_values

    @property
    def step_rationale(self) -> StepRationale | None:
        """Why the step runs what it runs: its analysis, else the search choice."""
        if self.analysis is not None:
            return AnalysisRationale.of(self.analysis)
        return self.rationale

    def counted_at(self, count: int | None) -> Criterion:
        """The criterion with a bind count that did not arrive replaced by the
        count its built step holds, which counts the same values."""
        if self.result_count is not None or count is None:
            return self
        return self.model_copy(
            update={
                "result_count": count,
                "measurements": [
                    m.model_copy(update={"count": count})
                    if m.kind == "bound_count" and m.count is None
                    else m
                    for m in self.measurements
                ],
            }
        )


class OperationalSpec(CamelModel):
    goal: str = ""
    interpreted_goal: str = ""
    organism_scope: str | None = None
    title: str = ""
    criteria: list[Criterion] = Field(default_factory=list)
    structure: SpecStructure | None = None
    dropped: list[DroppedCriterion] = Field(default_factory=list)
    open_slots: list[OpenSlot] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    operator_reads: list[OperatorReading] = Field(default_factory=list)
    unfinished: SkipJsonSchema[bool] = False

    @model_validator(mode="after")
    def _one_criterion_per_id(self) -> OperationalSpec:
        """A criterion id addresses one criterion, and one step once it is built."""
        ids = [c.id for c in self.criteria]
        repeated = sorted({cid for cid in ids if ids.count(cid) > 1})
        if repeated:
            msg = f"the spec names criteria {repeated} more than once"
            raise ValueError(msg)
        return self

    def unexpressed(self) -> list[UnexpressedText]:
        """Every requirement a drop holds open that no criterion of the spec links."""
        return [
            UnexpressedText(
                word=kept.requested_value,
                stated_in=kept.label,
                why=d.reason,
                requirement=kept,
            )
            for d in self.dropped
            for kept in d.requirements
            if not any(c.links(kept.id) for c in self.criteria)
        ]

    def counted_at(self, step_counts: Mapping[str, int | None]) -> OperationalSpec:
        """The spec with each criterion whose bind count did not arrive counted
        at its built step's count."""
        return self.model_copy(
            update={
                "criteria": [c.counted_at(step_counts.get(c.id)) for c in self.criteria]
            }
        )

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
        """Whether a build has criteria to mint and nothing holds it back."""
        built = [c for c in self.criteria if not c.pending_analysis]
        if self.unfinished or not built or self.structure is None or self.open_slots:
            return False
        return not self.asks_an_operator and all(
            c.bound and not c.open_params for c in built
        )

    @property
    def asks_an_operator(self) -> bool:
        return any(r.read == "disagrees" for r in self.held_operator_reads())

    def held_operator_reads(self) -> list[OperatorReading]:
        held = [] if self.structure is None else combine_nodes(self.structure.root)
        combines = [(criteria_under(n), n.operator) for n in held]
        return [r for r in self.operator_reads if any(r.reads(*c) for c in combines)]


def structure_criteria(structure: SpecStructure | None) -> frozenset[str]:
    """The criterion ids a structure states a step for."""
    if structure is None:
        return frozenset()
    return criteria_under(structure.root)
