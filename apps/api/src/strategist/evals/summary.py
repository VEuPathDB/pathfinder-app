"""The machine-readable result of one eval run: the logic layer's SLI feed.

The shape is ours, not the harness's, so a change of harness does not change
the feed. It answers one question per case and one per run: did this change
make the assistant worse at a real task.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field
from veupathdb.domain.parameters import PhyleticTree

from strategist.evals.case import CaseSplit, EvalCase, TaskType
from strategist.evals.difference import CaseDifference
from strategist.evals.distance import StrategyDistance
from strategist.evals.drift import DriftVerdict, classify, count_difference
from strategist.evals.geneset import GeneSetMetrics, GoldGeneSet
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
    ``refused_tools`` names the tool of each refused call, on a pass too.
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
    gene_set: GeneSetMetrics | None = None
    site_id: str = ""
    split: CaseSplit = "dev"
    task_type: TaskType | None = None
    tool_families: list[str] = Field(default_factory=list)
    family: str = ""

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
    *,
    gold_sets: Sequence[GoldGeneSet] = (),
) -> CaseResult:
    score = score_case(case, observed, taxonomy, gold_sets=gold_sets)
    return CaseResult(
        name=case.name,
        verdict=classify(case, observed, build, taxonomy=taxonomy, gold_sets=gold_sets),
        differences=score.differences,
        distance=score.distance,
        observed_count=answered_count(case.expected, observed),
        count_drift=count_difference(case, observed, build),
        refused_tools=observed.refused_tools,
        gene_set=score.gene_set,
        site_id=case.site_id,
        split=case.split,
        task_type=case.task_type,
        tool_families=case.tool_families,
        family=case.family,
    )


class EvalRunSummary(CamelModel):
    """Every case of one run, plus the numbers a trend is drawn from."""

    model_config = ConfigDict(frozen=True)

    harness: str
    provider: str
    assistant_id: str
    ran_at: str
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
    def pass_rate(self) -> float:
        """The share of the cases that ran which passed."""
        ran = len(self.cases) - self.not_run
        if not ran:
            return 0.0
        return round(_passed(self.cases) / ran, 4)


class SliceMetrics(CamelModel):
    """Aggregate pass and Jaccard metrics for one slice of a run."""

    model_config = ConfigDict(frozen=True)

    name: str
    case_count: int
    passed: int
    errored: int
    not_run: int
    pass_rate: float
    mean_jaccard: float | None = None


class AggregateRunSummary(CamelModel):
    """Aggregate-only summary omitting per-case names, prompts, and outputs."""

    model_config = ConfigDict(frozen=True)

    harness: str
    provider: str
    assistant_id: str
    ran_at: str
    case_count: int
    passed: int
    failed: int
    re_measure: int
    errored: int
    not_run: int
    refusals: int
    pass_rate: float
    mean_jaccard: float | None = None
    by_site: list[SliceMetrics] = Field(default_factory=list)
    by_task_type: list[SliceMetrics] = Field(default_factory=list)
    by_tool_family: list[SliceMetrics] = Field(default_factory=list)


def _slice_metrics(name: str, cases: Iterable[CaseResult]) -> SliceMetrics:
    items = list(cases)
    not_run = sum(1 for c in items if c.verdict == "not-run")
    ran = len(items) - not_run
    passed = _passed(items)
    jaccards = [c.gene_set.jaccard for c in items if c.gene_set is not None]
    mean_jaccard = round(sum(jaccards) / len(jaccards), 4) if jaccards else None
    return SliceMetrics(
        name=name,
        case_count=len(items),
        passed=passed,
        errored=sum(1 for c in items if c.errored),
        not_run=not_run,
        pass_rate=round(passed / ran, 4) if ran else 0.0,
        mean_jaccard=mean_jaccard,
    )


def _grouped_metrics(
    cases: Sequence[CaseResult],
    keys_of: dict[str, list[CaseResult]],
) -> list[SliceMetrics]:
    return [_slice_metrics(name, keys_of[name]) for name in sorted(keys_of)]


def aggregate_summary(summary: EvalRunSummary) -> AggregateRunSummary:
    """Strip per-case details and compute overall and per-slice aggregates."""
    by_site: dict[str, list[CaseResult]] = {}
    by_task: dict[str, list[CaseResult]] = {}
    by_tool: dict[str, list[CaseResult]] = {}
    for case in summary.cases:
        if case.site_id:
            by_site.setdefault(case.site_id, []).append(case)
        if case.task_type is not None:
            by_task.setdefault(case.task_type, []).append(case)
        for family in case.tool_families:
            by_tool.setdefault(family, []).append(case)
    jaccards = [c.gene_set.jaccard for c in summary.cases if c.gene_set is not None]
    mean_jaccard = round(sum(jaccards) / len(jaccards), 4) if jaccards else None
    return AggregateRunSummary(
        harness=summary.harness,
        provider=summary.provider,
        assistant_id=summary.assistant_id,
        ran_at=summary.ran_at,
        case_count=summary.case_count,
        passed=summary.passed,
        failed=summary.failed,
        re_measure=summary.re_measure,
        errored=summary.errored,
        not_run=summary.not_run,
        refusals=summary.refusals,
        pass_rate=summary.pass_rate,
        mean_jaccard=mean_jaccard,
        by_site=_grouped_metrics(summary.cases, by_site),
        by_task_type=_grouped_metrics(summary.cases, by_task),
        by_tool_family=_grouped_metrics(summary.cases, by_tool),
    )


def _passed(cases: list[CaseResult]) -> int:
    return _counted(cases, "pass")


def _counted(cases: list[CaseResult], verdict: CaseOutcome) -> int:
    """The cases that ran to a verdict and reached *verdict*."""
    return sum(1 for case in cases if case.verdict == verdict and not case.error)


__all__ = [
    "AggregateRunSummary",
    "CaseOutcome",
    "CaseResult",
    "EvalRunSummary",
    "SliceMetrics",
    "aggregate_summary",
    "judged",
]
