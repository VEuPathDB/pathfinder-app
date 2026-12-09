"""Paired cluster-bootstrap comparison and decision-rule evaluation."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Literal

import numpy as np
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

from strategist.evals.case import CaseSplit
from strategist.evals.summary import CaseResult, EvalRunSummary

CompareMetric = Literal["pass_rate", "mean_jaccard"]
DecisionOutcome = Literal["ship", "reject", "inconclusive", "no-rule"]


class DecisionRule(CamelModel):
    """Pre-committed acceptance criterion for a benchmark comparison."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)
    split: CaseSplit = "judge"
    metric: CompareMetric = "pass_rate"
    min_overall_lower_bound: float = -0.02
    slice_floors: dict[str, float] = Field(default_factory=dict)
    max_error_rate: float = Field(default=0.05, ge=0.0, le=1.0)


class CompareConfig(CamelModel):
    """Configuration for paired comparison and cluster bootstrap."""

    model_config = ConfigDict(frozen=True)

    label_a: str = "A"
    label_b: str = "B"
    metric: CompareMetric = "pass_rate"
    rule: DecisionRule | None = None
    n_resamples: int = Field(default=10_000, ge=1)
    seed: int = 0


class SliceDelta(CamelModel):
    """Paired arm comparison over one slice of cases."""

    model_config = ConfigDict(frozen=True)

    name: str
    n_cases: int
    n_clusters: int
    arm_a: float
    arm_b: float
    delta: float
    ci_low: float
    ci_high: float
    discordant_b_better: int
    discordant_a_better: int
    sign_test_p: float


class ComparisonReport(CamelModel):
    """Full paired comparison with cluster bootstrap CIs and decision."""

    model_config = ConfigDict(frozen=True)

    arm_a_label: str
    arm_b_label: str
    seeds_a: int
    seeds_b: int
    metric: CompareMetric
    overall: SliceDelta
    by_site: list[SliceDelta] = Field(default_factory=list)
    by_task_type: list[SliceDelta] = Field(default_factory=list)
    by_tool_family: list[SliceDelta] = Field(default_factory=list)
    flip_rate_a: float
    flip_rate_b: float
    error_rate_a: float
    error_rate_b: float
    decision: DecisionOutcome
    decision_reasons: list[str] = Field(default_factory=list)


def exact_sign_test(b_better: int, a_better: int) -> float:
    """Two-sided exact binomial test p-value (p=0.5) on discordant counts."""
    total = b_better + a_better
    if total == 0:
        return 1.0
    extreme = min(b_better, a_better)
    tail = sum(math.comb(total, k) for k in range(extreme + 1)) / (2**total)
    return float(min(1.0, 2.0 * tail))


_MIN_SEEDS_FOR_FLIP = 2


def flip_rate(runs: Sequence[EvalRunSummary]) -> float:
    """Mean pairwise pass/fail disagreement across seeds per case."""
    by_case: dict[str, list[bool]] = {}
    for run in runs:
        for case in run.cases:
            if case.verdict != "not-run":
                by_case.setdefault(case.name, []).append(case.passed)
    case_rates: list[float] = []
    for outcomes in by_case.values():
        n = len(outcomes)
        if n < _MIN_SEEDS_FOR_FLIP:
            case_rates.append(0.0)
            continue
        disagree = sum(
            1 for i in range(n) for j in range(i + 1, n) if outcomes[i] != outcomes[j]
        )
        pairs = n * (n - 1) // 2
        case_rates.append(disagree / pairs)
    return sum(case_rates) / len(case_rates) if case_rates else 0.0


def _error_rate(runs: Sequence[EvalRunSummary]) -> float:
    total = sum(len(run.cases) for run in runs)
    if total == 0:
        return 0.0
    errors = sum(1 for run in runs for case in run.cases if case.errored)
    return errors / total


def _score_of(case: CaseResult, metric: CompareMetric) -> float | None:
    if case.verdict == "not-run":
        return None
    if metric == "mean_jaccard":
        return (
            case.gene_set.jaccard
            if case.gene_set is not None
            else (1.0 if case.passed else 0.0)
        )
    return 1.0 if case.passed else 0.0


class _PairedCase(CamelModel):
    model_config = ConfigDict(frozen=True)

    name: str
    cluster: str
    site_id: str
    task_type: str | None
    tool_families: list[str]
    score_a: float
    score_b: float


def _case_means(
    runs: Sequence[EvalRunSummary], metric: CompareMetric
) -> tuple[dict[str, list[float]], dict[str, CaseResult]]:
    scores: dict[str, list[float]] = {}
    meta: dict[str, CaseResult] = {}
    for run in runs:
        for case in run.cases:
            meta.setdefault(case.name, case)
            val = _score_of(case, metric)
            if val is not None:
                scores.setdefault(case.name, []).append(val)
    return scores, meta


def _paired_cases(
    arm_a: Sequence[EvalRunSummary],
    arm_b: Sequence[EvalRunSummary],
    metric: CompareMetric,
) -> list[_PairedCase]:
    scores_a, meta_a = _case_means(arm_a, metric)
    scores_b, meta_b = _case_means(arm_b, metric)
    shared = sorted(set(scores_a) & set(scores_b))
    paired: list[_PairedCase] = []
    for name in shared:
        ca, cb = meta_a[name], meta_b[name]
        paired.append(
            _PairedCase(
                name=name,
                cluster=ca.family or cb.family or name,
                site_id=ca.site_id or cb.site_id,
                task_type=ca.task_type or cb.task_type,
                tool_families=ca.tool_families or cb.tool_families,
                score_a=sum(scores_a[name]) / len(scores_a[name]),
                score_b=sum(scores_b[name]) / len(scores_b[name]),
            )
        )
    return paired


def _cluster_bootstrap(
    cases: Sequence[_PairedCase],
    *,
    n_resamples: int,
    seed: int,
) -> tuple[float, float, int]:
    by_cluster: dict[str, list[float]] = {}
    for item in cases:
        by_cluster.setdefault(item.cluster, []).append(item.score_b - item.score_a)
    clusters = list(by_cluster.values())
    n_clusters = len(clusters)
    if n_clusters == 0:
        return 0.0, 0.0, 0
    if n_clusters == 1:
        mean_val = float(np.mean(clusters[0]))
        return mean_val, mean_val, 1
    rng = np.random.default_rng(seed)
    means = np.empty(n_resamples, dtype=float)
    for idx in range(n_resamples):
        picked = rng.integers(0, n_clusters, size=n_clusters)
        drawn = [delta for cluster_id in picked for delta in clusters[int(cluster_id)]]
        means[idx] = float(np.mean(drawn))
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high), n_clusters


def _slice_delta(
    name: str, cases: Sequence[_PairedCase], *, n_resamples: int, seed: int
) -> SliceDelta:
    if not cases:
        return SliceDelta(
            name=name,
            n_cases=0,
            n_clusters=0,
            arm_a=0.0,
            arm_b=0.0,
            delta=0.0,
            ci_low=0.0,
            ci_high=0.0,
            discordant_b_better=0,
            discordant_a_better=0,
            sign_test_p=1.0,
        )
    mean_a = sum(c.score_a for c in cases) / len(cases)
    mean_b = sum(c.score_b for c in cases) / len(cases)
    delta = mean_b - mean_a
    ci_low, ci_high, n_clusters = _cluster_bootstrap(
        cases, n_resamples=n_resamples, seed=seed
    )
    b_better = sum(1 for c in cases if c.score_b > c.score_a)
    a_better = sum(1 for c in cases if c.score_a > c.score_b)
    return SliceDelta(
        name=name,
        n_cases=len(cases),
        n_clusters=n_clusters,
        arm_a=round(mean_a, 4),
        arm_b=round(mean_b, 4),
        delta=round(delta, 4),
        ci_low=round(ci_low, 4),
        ci_high=round(ci_high, 4),
        discordant_b_better=b_better,
        discordant_a_better=a_better,
        sign_test_p=round(exact_sign_test(b_better, a_better), 6),
    )


def _reject_reason(
    rule: DecisionRule,
    overall: SliceDelta,
    slices: dict[str, SliceDelta],
    error_rate_b: float,
) -> str | None:
    if error_rate_b > rule.max_error_rate:
        return f"error_rate_b={error_rate_b:.3f} > max {rule.max_error_rate:.3f}"
    if overall.ci_high < rule.min_overall_lower_bound:
        return f"overall ci_high={overall.ci_high:.4f} < {rule.min_overall_lower_bound:.4f}"
    for name, floor in sorted(rule.slice_floors.items()):
        slice_item = slices.get(name)
        if slice_item is not None and slice_item.ci_high < floor:
            return f"slice {name} ci_high={slice_item.ci_high:.4f} < {floor:.4f}"
    return None


def _inconclusive_reason(
    rule: DecisionRule,
    overall: SliceDelta,
    slices: dict[str, SliceDelta],
) -> str | None:
    if overall.ci_low < rule.min_overall_lower_bound:
        return (
            f"overall ci_low={overall.ci_low:.4f} < {rule.min_overall_lower_bound:.4f}"
        )
    for name, floor in sorted(rule.slice_floors.items()):
        slice_item = slices.get(name)
        if slice_item is None:
            return f"slice {name!r} missing"
        if slice_item.ci_low < floor:
            return f"slice {name} ci_low={slice_item.ci_low:.4f} < {floor:.4f}"
    return None


def _evaluate_rule(
    rule: DecisionRule | None,
    overall: SliceDelta,
    slices: dict[str, SliceDelta],
    error_rate_b: float,
) -> tuple[DecisionOutcome, list[str]]:
    if rule is None:
        return "no-rule", []
    rejected = _reject_reason(rule, overall, slices, error_rate_b)
    if rejected is not None:
        return "reject", [rejected]
    inconclusive = _inconclusive_reason(rule, overall, slices)
    if inconclusive is not None:
        return "inconclusive", [inconclusive]
    return "ship", ["all lower bounds meet rule"]


def compare_arms(
    arm_a: Sequence[EvalRunSummary],
    arm_b: Sequence[EvalRunSummary],
    config: CompareConfig | None = None,
) -> ComparisonReport:
    """Compare two multi-seed arms using cluster bootstrap and sign tests."""
    cfg = config or CompareConfig()
    metric = cfg.rule.metric if cfg.rule is not None else cfg.metric
    paired = _paired_cases(arm_a, arm_b, metric)
    overall = _slice_delta(
        "overall", paired, n_resamples=cfg.n_resamples, seed=cfg.seed
    )
    site_groups: dict[str, list[_PairedCase]] = {}
    task_groups: dict[str, list[_PairedCase]] = {}
    tool_groups: dict[str, list[_PairedCase]] = {}
    for item in paired:
        if item.site_id:
            site_groups.setdefault(item.site_id, []).append(item)
        if item.task_type:
            task_groups.setdefault(item.task_type, []).append(item)
        for family in item.tool_families:
            tool_groups.setdefault(family, []).append(item)
    by_site = [
        _slice_delta(k, site_groups[k], n_resamples=cfg.n_resamples, seed=cfg.seed)
        for k in sorted(site_groups)
    ]
    by_task = [
        _slice_delta(k, task_groups[k], n_resamples=cfg.n_resamples, seed=cfg.seed)
        for k in sorted(task_groups)
    ]
    by_tool = [
        _slice_delta(k, tool_groups[k], n_resamples=cfg.n_resamples, seed=cfg.seed)
        for k in sorted(tool_groups)
    ]
    slice_map = {s.name: s for s in [*by_site, *by_task, *by_tool]}
    err_a, err_b = _error_rate(arm_a), _error_rate(arm_b)
    decision, reasons = _evaluate_rule(cfg.rule, overall, slice_map, err_b)
    return ComparisonReport(
        arm_a_label=cfg.label_a,
        arm_b_label=cfg.label_b,
        seeds_a=len(arm_a),
        seeds_b=len(arm_b),
        metric=metric,
        overall=overall,
        by_site=by_site,
        by_task_type=by_task,
        by_tool_family=by_tool,
        flip_rate_a=round(flip_rate(arm_a), 4),
        flip_rate_b=round(flip_rate(arm_b), 4),
        error_rate_a=round(err_a, 4),
        error_rate_b=round(err_b, 4),
        decision=decision,
        decision_reasons=reasons,
    )


__all__ = [
    "CompareConfig",
    "CompareMetric",
    "ComparisonReport",
    "DecisionOutcome",
    "DecisionRule",
    "SliceDelta",
    "compare_arms",
    "exact_sign_test",
    "flip_rate",
]
