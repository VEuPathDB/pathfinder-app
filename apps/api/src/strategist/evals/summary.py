"""The machine-readable result of one eval run: the logic layer's SLI feed.

The shape is ours, not the harness's, so a change of harness does not change
the feed. It answers one question per case and one per run: did this change
make the assistant worse at a real task.
"""

from __future__ import annotations

from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import PhyleticTree

from strategist.domain.modes import BuildAgent
from strategist.evals.case import EvalCase
from strategist.evals.difference import CaseDifference
from strategist.evals.distance import StrategyDistance
from strategist.evals.drift import DriftVerdict, classify, count_difference
from strategist.evals.scoring import ObservedOutcome, answered_count, score_case

# A case whose turn never reached the product, such as a site login that did
# not answer, is not run: it says nothing of the assistant.
type CaseOutcome = DriftVerdict | Literal["not-run"]


class CaseResult(CamelModel):
    """One case's verdict, the differences behind it, and how far off it is.

    The distance is carried on a pass too: a trend is drawn from how far a run
    moved, not only from whether it crossed the line. ``observed_count`` is the
    root count the run produced, and ``count_drift`` names it and the build it
    was read on beside the recorded count, whenever the two differ.
    ``refused_tools`` names the tool of each refused call, on a pass too, and
    ``assumed`` the applied values the request did not state, None when uncounted.
    A case not run carries why in ``error``.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    verdict: CaseOutcome
    differences: list[CaseDifference] = Field(default_factory=list)
    distance: StrategyDistance | None = None
    observed_count: int | None = None
    count_drift: CaseDifference | None = None
    error: str = ""
    duration_seconds: float = 0.0
    refused_tools: list[str] = Field(default_factory=list)
    assumed: int | None = None

    @computed
    def passed(self) -> bool:
        return self.verdict == "pass" and not self.error

    @computed
    def errored(self) -> bool:
        """Whether the case ran and broke before it reached a verdict."""
        return self.verdict == "fail" and bool(self.error)


def judged(
    case: EvalCase,
    observed: ObservedOutcome,
    build: str,
    taxonomy: PhyleticTree | None,
) -> CaseResult:
    score = score_case(case, observed, taxonomy)
    return CaseResult(
        name=case.name,
        verdict=classify(case, observed, build, taxonomy=taxonomy),
        differences=score.differences,
        distance=score.distance,
        observed_count=answered_count(case.expected, observed),
        count_drift=count_difference(case, observed, build),
        refused_tools=observed.refused_tools,
        assumed=observed.assumed,
    )


class EvalRunSummary(CamelModel):
    """Every case of one run, plus the numbers a trend is drawn from."""

    model_config = ConfigDict(frozen=True)

    harness: str
    provider: str
    assistant_id: str
    ran_at: str
    build_agent: BuildAgent = "pipeline"
    cases: list[CaseResult] = Field(default_factory=list)

    @computed
    def case_count(self) -> int:
        return len(self.cases)

    @computed
    def passed(self) -> int:
        return _passed(self.cases)

    @computed
    def failed(self) -> int:
        return _counted(self.cases, "fail")

    @computed
    def re_measure(self) -> int:
        return _counted(self.cases, "re-measure")

    @computed
    def errored(self) -> int:
        return sum(1 for case in self.cases if case.errored)

    @computed
    def not_run(self) -> int:
        return sum(1 for case in self.cases if case.verdict == "not-run")

    @computed
    def refusals(self) -> int:
        return sum(len(case.refused_tools) for case in self.cases)

    @computed
    def assumed(self) -> int | None:
        counted = [case.assumed for case in self.cases if case.assumed is not None]
        return sum(counted) if counted else None

    @computed
    def pass_rate(self) -> float:
        """The share of the cases that ran which passed."""
        ran = len(self.cases) - self.not_run
        if not ran:
            return 0.0
        return round(_passed(self.cases) / ran, 4)


def _passed(cases: list[CaseResult]) -> int:
    return _counted(cases, "pass")


def _counted(cases: list[CaseResult], verdict: CaseOutcome) -> int:
    """The cases that ran to a verdict and reached *verdict*."""
    return sum(1 for case in cases if case.verdict == verdict and not case.error)


__all__ = ["CaseOutcome", "CaseResult", "EvalRunSummary", "judged"]
