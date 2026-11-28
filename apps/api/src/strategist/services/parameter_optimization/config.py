"""Configuration, input, and result types for parameter optimization."""

from dataclasses import dataclass
from typing import Literal, Self

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field, model_validator
from veupathdb.domain.parameters import ParamValue
from veupathdb.wdk import WDKParameter
from veupathdb_mcp.controls import (
    ControlTestResult,
    ControlValueFormat,
    NegativeControls,
    PositiveControls,
)

from strategist.domain.evidence import NamedControlSet
from strategist.services.experiment.metrics import metrics_from_control_result
from strategist.services.experiment.scored_comparison import (
    Objective,
    Ranking,
    ScoredVariant,
    ranked_winner,
)
from strategist.services.experiment.types import ExperimentMetrics, ParameterType

# A control test under either floor is the signal that the step's parameters
# are worth sweeping.
SWEEP_RECALL_FLOOR = 0.7
SWEEP_MCC_FLOOR = 0.3

# How many trials a sweep runs when the caller names no budget.
SWEEP_BUDGET = 30

# A sweep compares settings, so it needs at least two trials; each trial is one
# WDK strategy, so the ceiling bounds what one call can spend.
SWEEP_BUDGET_MIN = 2
SWEEP_BUDGET_MAX = 200


class ParameterSpec(CamelModel):
    """Describes a single parameter to optimise. Field names match WDK wire."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)
    param_type: ParameterType = Field(alias="type")
    min: float | None = None
    max: float | None = None
    log_scale: bool = False
    step: float | None = None
    choices: list[str] | None = None

    @model_validator(mode="after")
    def _validate_constraints(self) -> Self:
        if self.min is not None and self.max is not None and self.min >= self.max:
            msg = f"'min' ({self.min}) must be strictly less than 'max' ({self.max})"
            raise ValueError(msg)
        if self.step is not None and self.step <= 0:
            msg = f"'step' must be positive, got {self.step}"
            raise ValueError(msg)
        return self


class SweepPlan(CamelModel):
    """The grid one sweep varies, the values it holds fixed, and the declaration
    that reads each swept parameter's levels."""

    model_config = ConfigDict(frozen=True)

    parameter_space: list[ParameterSpec] = Field(default_factory=list)
    fixed_parameters: dict[str, ParamValue] = Field(default_factory=dict)
    declarations: dict[str, WDKParameter] = Field(default_factory=dict)


class SweepVariantSpec(CamelModel):
    """One concrete parameter configuration in a sweep grid.

    Frozen: instances flow through the parallel fan-out path and must
    not mutate after construction. Each variant evaluates one WDK trial.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    params: dict[str, ParamValue] = Field(default_factory=dict)


VariantStatus = Literal["success", "failed"]


class SweepVariantResult(CamelModel):
    """Outcome of a single variant evaluation in a parallel sweep.

    ``status="success"`` rows carry each control the trial was given, filed by
    whether the setting returned it. ``status="failed"`` rows populate
    ``error`` with the exception message.
    """

    variant_id: str
    status: VariantStatus
    params: dict[str, ParamValue] = Field(default_factory=dict)
    estimated_size: int | None = None
    positive: PositiveControls | None = None
    negative: NegativeControls | None = None
    error: str | None = None

    @computed
    def metrics(self) -> ExperimentMetrics | None:
        if self.status != "success":
            return None
        return metrics_from_control_result(
            ControlTestResult(positive=self.positive, negative=self.negative)
        )

    def scored(self, label: str, search_name: str) -> ScoredVariant:
        metrics = self.metrics
        if metrics is None:
            return ScoredVariant(label=label, search_name=search_name, error=self.error)
        return ScoredVariant(
            label=label,
            search_name=search_name,
            mcc=metrics.mcc,
            balanced_accuracy=metrics.balanced_accuracy,
            f1=metrics.f1_score,
            sensitivity=metrics.sensitivity,
            precision=metrics.precision,
            control_hits=[
                *([] if self.positive is None else self.positive.recovered_ids),
                *([] if self.negative is None else self.negative.admitted_ids),
            ],
        )


class SweepResult(CamelModel):
    """Top-level output of a parallel parameter sweep.

    ``variants`` preserves the input order from the Cartesian grid so the
    UI lane order matches the spec.
    """

    variants: list[SweepVariantResult]
    # The search every setting ran, and the metric the settings rank by.
    search_name: str
    objective: Objective = "f1"
    # The saved set every setting was scored on.
    control_set: NamedControlSet

    def ranking(self) -> Ranking:
        return ranked_winner(
            [v.scored(v.variant_id, self.search_name) for v in self.variants],
            self.objective,
        )

    @computed
    def ranked_by(self) -> Objective:
        return self.ranking().metric

    @computed
    def best(self) -> SweepVariantResult | None:
        winner = self.ranking().winner
        if winner is None:
            return None
        return next(v for v in self.variants if v.variant_id == winner.label)


@dataclass(frozen=True, slots=True)
class SweepTarget:
    """Inputs that define the WDK target search for every variant."""

    site_id: str
    record_type: str
    search_name: str
    fixed_parameters: dict[str, ParamValue]


@dataclass(frozen=True, slots=True)
class SweepControls:
    """Inputs that define the controls intersection for scoring."""

    controls_search_name: str
    controls_param_name: str
    controls_value_format: ControlValueFormat
    controls_extra_parameters: dict[str, ParamValue]
    positive_controls: list[str] | None
    negative_controls: list[str] | None
    id_field: str | None
