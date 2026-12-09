"""Unit tests for integrating gene-set grading, reply checks, and aggregates."""

from __future__ import annotations

import datetime

from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
    GatePolicy,
)
from strategist.evals.drift import classify
from strategist.evals.geneset import GoldGeneSet, GoldReading, GoldStepSpec
from strategist.evals.scoring import ObservedOutcome, score_case
from strategist.evals.summary import EvalRunSummary, aggregate_summary, judged


def _case(
    expected: ExpectedOutcome,
    *,
    site_id: str = "plasmodb",
    policy: GatePolicy = "auto",
) -> EvalCase:
    return EvalCase(
        name="gene-set-case",
        turns=["Find genes with signal peptides"],
        site_id=site_id,
        assistant_id="strategist",
        rationale="pins gene-set outcome",
        expected=expected,
        gates=GatePlan(policy=policy),
        provenance=CaseProvenance(
            site=site_id,
            assistant="strategist",
            origin="uat-flow",
            reference="uat/s1",
            added_at="2026-12-09",
        ),
        split="judge",
        task_type="build",
        tool_families=["signalp"],
        family="signalp-family",
    )


def _gold(gene_ids: list[str]) -> list[GoldGeneSet]:
    return [
        GoldGeneSet(
            case_name="gene-set-case",
            reading_index=0,
            site_id="plasmodb",
            host="muharram.plasmodb.org",
            build="72",
            measured_on=datetime.date(2026, 12, 9),
            record_type="transcript",
            gene_ids=gene_ids,
        )
    ]


def test_gold_sets_accept_equivalent_structure_and_skip_exact_shape() -> None:
    case = _case(
        ExpectedOutcome(
            builds_strategy=True,
            structure="(A INTERSECT B)",
            step_count=3,
            root_operator="INTERSECT",
            reply_states_root_count=True,
            gold_readings=[
                GoldReading(
                    label="canonical",
                    tree=GoldStepSpec(search_name="GenesWithSignalPeptide"),
                )
            ],
        )
    )
    observed = ObservedOutcome(
        built_strategy=True,
        structure="EquivalentSearch",
        record_type="transcript",
        step_count=1,
        root_count=2,
        gene_ids=["G1", "G2"],
        reply_text="Built EquivalentSearch returning 2 genes.",
    )
    score = score_case(case, observed, gold_sets=_gold(["G1", "G2"]))
    assert score.differences == []
    assert score.passed is True
    assert score.gene_set is not None
    assert score.gene_set.jaccard == 1.0
    assert (
        classify(case, observed, "72", taxonomy=None, gold_sets=_gold(["G1", "G2"]))
        == "pass"
    )


def test_reply_states_root_count_and_exact_answer_count_fail_silent_replies() -> None:
    build_case = _case(
        ExpectedOutcome(builds_strategy=True, reply_states_root_count=True)
    )
    silent_build = ObservedOutcome(
        built_strategy=True,
        record_type="transcript",
        root_count=2,
        gene_ids=["G1", "G2"],
        reply_text="",
    )
    build_score = score_case(build_case, silent_build, gold_sets=_gold(["G1", "G2"]))
    assert [d.field for d in build_score.differences] == ["replyStatesRootCount"]

    answer_case = _case(
        ExpectedOutcome(builds_strategy=False, exact_answer_count=5720),
        policy="leave",
    )
    wrong_answer = ObservedOutcome(
        built_strategy=False, reply_text="There are 5,000 genes."
    )
    right_answer = ObservedOutcome(
        built_strategy=False, reply_text="There are 5,720 genes."
    )
    assert [d.field for d in score_case(answer_case, wrong_answer).differences] == [
        "exactAnswerCount"
    ]
    assert score_case(answer_case, right_answer).differences == []


def test_judged_and_aggregate_summary_hide_per_case_details() -> None:
    case = _case(
        ExpectedOutcome(builds_strategy=True, reply_states_root_count=True),
        site_id="plasmodb",
    )
    observed = ObservedOutcome(
        built_strategy=True,
        record_type="transcript",
        root_count=2,
        gene_ids=["G1", "G2"],
        reply_text="Returned 2 genes.",
    )
    result = judged(case, observed, "72", None, gold_sets=_gold(["G1", "G2"]))
    assert result.passed is True
    assert result.site_id == "plasmodb"
    assert result.split == "judge"
    assert result.task_type == "build"
    assert result.tool_families == ["signalp"]
    assert result.family == "signalp-family"
    assert result.gene_set is not None
    assert result.gene_set.jaccard == 1.0

    summary = EvalRunSummary(
        harness="pydantic-evals",
        provider="openai",
        assistant_id="strategist",
        ran_at="2026-12-09T20:00:00+00:00",
        cases=[result],
    )
    agg = aggregate_summary(summary)
    assert agg.case_count == 1
    assert agg.passed == 1
    assert agg.pass_rate == 1.0
    assert agg.mean_jaccard == 1.0
    assert [(s.name, s.pass_rate) for s in agg.by_site] == [("plasmodb", 1.0)]
    assert [(s.name, s.pass_rate) for s in agg.by_task_type] == [("build", 1.0)]
    assert [(s.name, s.pass_rate) for s in agg.by_tool_family] == [("signalp", 1.0)]
