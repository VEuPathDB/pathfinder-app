"""Unit tests for cluster bootstrap comparison and decision rules."""

from __future__ import annotations

import pytest

from strategist.evals.geneset import GeneSetMetrics
from strategist.evals.stats import (
    CompareConfig,
    DecisionRule,
    compare_arms,
    exact_sign_test,
    flip_rate,
)
from strategist.evals.summary import CaseResult, EvalRunSummary


def _result(
    name: str,
    *,
    passed: bool,
    jaccard: float,
    site_id: str = "plasmodb",
    family: str = "",
) -> CaseResult:
    return CaseResult(
        name=name,
        verdict="pass" if passed else "fail",
        site_id=site_id,
        task_type="build",
        tool_families=["signalp"],
        family=family,
        gene_set=GeneSetMetrics(
            precision=jaccard,
            recall=jaccard,
            f1=jaccard,
            jaccard=jaccard,
            observed_count=10,
            gold_count=10,
        ),
    )


def _summary(cases: list[CaseResult]) -> EvalRunSummary:
    return EvalRunSummary(
        harness="pydantic-evals",
        provider="openai",
        assistant_id="strategist",
        ran_at="2026-12-09T20:00:00+00:00",
        cases=cases,
    )


def test_exact_sign_test_matches_binomial_two_sided_probability() -> None:
    assert exact_sign_test(0, 0) == 1.0
    assert exact_sign_test(6, 0) == pytest.approx(2 * (0.5**6))
    assert exact_sign_test(3, 3) == 1.0


def test_flip_rate_computes_pairwise_disagreement_across_seeds() -> None:
    run1 = _summary(
        [_result("a", passed=True, jaccard=1.0), _result("b", passed=True, jaccard=1.0)]
    )
    run2 = _summary(
        [
            _result("a", passed=False, jaccard=0.0),
            _result("b", passed=True, jaccard=1.0),
        ]
    )
    run3 = _summary(
        [_result("a", passed=True, jaccard=1.0), _result("b", passed=True, jaccard=1.0)]
    )
    # Case a has 2 disagreements out of 3 pairs (2/3); case b has 0. Mean = 1/3.
    assert flip_rate([run1, run2, run3]) == pytest.approx(1 / 3)


def test_compare_arms_clusters_by_family_and_evaluates_decision_rule() -> None:
    names = [f"c{i}" for i in range(12)]
    arm_a = [
        _summary(
            [
                _result(
                    name,
                    passed=(i % 3 == 0),
                    jaccard=1.0 if i % 3 == 0 else 0.2,
                    site_id="plasmodb" if i < 6 else "veupathdb",
                    family=f"fam-{i // 2}",
                )
                for i, name in enumerate(names)
            ]
        )
        for _ in range(2)
    ]
    arm_b = [
        _summary(
            [
                _result(
                    name,
                    passed=True,
                    jaccard=1.0,
                    site_id="plasmodb" if i < 6 else "veupathdb",
                    family=f"fam-{i // 2}",
                )
                for i, name in enumerate(names)
            ]
        )
        for _ in range(2)
    ]
    rule = DecisionRule(
        name="improve-build",
        min_overall_lower_bound=0.10,
        slice_floors={"signalp": 0.10},
        max_error_rate=0.05,
    )
    report = compare_arms(
        arm_a,
        arm_b,
        CompareConfig(label_a="base", label_b="cand", rule=rule, n_resamples=500),
    )
    assert report.overall.n_cases == 12
    assert report.overall.n_clusters == 6
    assert report.overall.arm_b == 1.0
    assert report.overall.delta > 0.5
    assert report.overall.ci_low >= 0.10
    assert report.decision == "ship"
    assert report.overall.discordant_b_better == 8
    assert report.overall.discordant_a_better == 0
    assert report.overall.sign_test_p < 0.01
