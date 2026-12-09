"""Unit tests for dev-site benchmark CLI commands in evals.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from strategist.devtools import evals
from strategist.devtools.benchmark_golds import DeriveFailure, DeriveSummary
from strategist.devtools.eval_runner import CorpusRun
from strategist.evals.case import (
    CaseProvenance,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
)
from strategist.evals.gold_cache import GoldCache
from strategist.evals.stats import ComparisonReport, DecisionRule
from strategist.evals.store import write_case
from strategist.evals.summary import AggregateRunSummary, CaseResult, EvalRunSummary
from strategist.evals.triage import CorpusTriageReport
from strategist.platform.stage_sites import qa_sites_file

_QA = str(qa_sites_file())


def _sample_case(
    name: str = "bench-case",
    *,
    site_id: str = "plasmodb",
    builds_strategy: bool | None = True,
    jaccard_threshold: float = 0.9,
) -> EvalCase:
    return EvalCase(
        name=name,
        turns=["find genes with signal peptides"],
        site_id=site_id,
        assistant_id="strategist",
        rationale="benchmark case",
        expected=ExpectedOutcome(
            builds_strategy=builds_strategy,
            jaccard_threshold=jaccard_threshold,
        ),
        gates=GatePlan(policy="leave"),
        provenance=CaseProvenance(
            site=site_id,
            assistant="strategist",
            origin="cataloged-failure",
            reference="bench.md",
            added_at="2026-12-09",
        ),
    )


def _write_summary(
    path: Path,
    outcomes: list[tuple[str, str, str]],
    *,
    ran_at: str = "2026-12-09T00:00:00+00:00",
) -> Path:
    summary = EvalRunSummary(
        harness="pydantic-evals",
        provider="mock",
        assistant_id="strategist",
        ran_at=ran_at,
        cases=[
            CaseResult(
                name=name,
                verdict="pass" if verdict == "pass" else "fail",
                site_id="plasmodb",
                task_type="build",
                family=family,
            )
            for name, verdict, family in outcomes
        ],
    )
    path.write_text(summary.model_dump_json(by_alias=True, indent=2) + "\n")
    return path


def test_cli_triage_and_compare_write_valid_reports(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    corpus_dir = tmp_path / "corpus"
    write_case(_sample_case("triage-a", builds_strategy=False), directory=corpus_dir)
    triage_out = tmp_path / "triage.json"

    assert (
        evals.main(["triage", "--corpus", str(corpus_dir), "--out", str(triage_out)])
        == 0
    )
    report = CorpusTriageReport.model_validate_json(triage_out.read_text())
    assert report.total_cases == 1
    assert report.passes_do_nothing == ["triage-a"]

    arm_a = _write_summary(
        tmp_path / "a1.json", [("c1", "fail", "f1"), ("c2", "fail", "f2")]
    )
    arm_b = _write_summary(
        tmp_path / "b1.json", [("c1", "pass", "f1"), ("c2", "pass", "f2")]
    )
    rule_path = tmp_path / "rule.json"
    rule_path.write_text(
        DecisionRule(name="ship-rule", min_overall_lower_bound=0.0).model_dump_json(
            by_alias=True, indent=2
        )
    )
    cmp_out = tmp_path / "compare.json"

    assert (
        evals.main(
            [
                "compare",
                "--arm-a",
                str(arm_a),
                "--arm-b",
                str(arm_b),
                "--rule",
                str(rule_path),
                "--resamples",
                "200",
                "--out",
                str(cmp_out),
            ]
        )
        == 0
    )
    printed = capsys.readouterr().out
    assert "decision: ship" in printed.lower()
    compared = ComparisonReport.model_validate_json(cmp_out.read_text())
    assert compared.decision == "ship"
    assert compared.overall.delta == pytest.approx(1.0)


@pytest.mark.usefixtures("restored_sites_file")
def test_cli_run_flags_and_aggregate_output(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    corpus_dir = tmp_path / "corpus"
    write_case(_sample_case("secret-case", builds_strategy=False), directory=corpus_dir)
    out_offline = tmp_path / "offline.json"

    assert (
        evals.main(
            [
                "run",
                "--baseline",
                "do-nothing",
                "--corpus",
                str(corpus_dir),
                "--aggregate-only",
                "--out",
                str(out_offline),
            ]
        )
        == 0
    )
    agg = AggregateRunSummary.model_validate_json(out_offline.read_text())
    assert agg.passed == 1
    assert "secret-case" not in capsys.readouterr().out

    with pytest.raises(SystemExit) as exited:
        evals.main(["run", "--corpus", str(corpus_dir)])
    assert exited.value.code == 2

    captured_runs: list[CorpusRun] = []

    async def _fake_multi(*, run_root: Path, run: CorpusRun) -> list[EvalRunSummary]:
        del run_root
        captured_runs.append(run)
        return [
            EvalRunSummary(
                harness="pydantic-evals",
                provider="mock",
                assistant_id="strategist",
                ran_at="2026-12-09T00:00:00+00:00",
                cases=[
                    CaseResult(name="secret-case", verdict="pass", site_id="plasmodb")
                ],
            )
            for _ in range(run.seeds)
        ]

    monkeypatch.setattr(evals, "run_multi_seed", _fake_multi)
    gold_dir = tmp_path / "golds"
    agg_out = tmp_path / "multi-agg.json"
    assert (
        evals.main(
            [
                "run",
                "--sites",
                _QA,
                "--corpus",
                str(corpus_dir),
                "--gold-cache",
                str(gold_dir),
                "--seeds",
                "2",
                "--concurrency",
                "3",
                "--sweep-wdk",
                "--via-worker",
                "--model",
                "openai:gpt-6-luna",
                "--aggregate-only",
                "--out",
                str(agg_out),
            ]
        )
        == 0
    )
    assert len(captured_runs) == 1
    sent = captured_runs[0]
    assert sent.corpus_dir == corpus_dir
    assert sent.gold_cache_dir == gold_dir
    assert sent.seeds == 2
    assert sent.concurrency == 3
    assert sent.sweep_wdk is True
    assert sent.via_worker is True
    assert sent.aggregate_only is True
    assert sent.model == "openai:gpt-6-luna"
    assert "secret-case" not in capsys.readouterr().out
    seed_agg = AggregateRunSummary.model_validate_json(
        (tmp_path / "multi-agg.seed-1.json").read_text()
    )
    assert seed_agg.passed == 1


@pytest.mark.usefixtures("restored_sites_file")
def test_cli_derive_golds_reports_exit_code(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    corpus_dir = tmp_path / "corpus"
    cache_dir = tmp_path / "golds"
    write_case(_sample_case("gold-one"), directory=corpus_dir)

    seen_roots: list[Path] = []
    outcomes = [
        DeriveSummary(derived=1, skipped=0, failed=0),
        DeriveSummary(
            derived=0,
            skipped=0,
            failed=1,
            failures=[DeriveFailure(case_name="gold-one", error="wdk 500")],
        ),
    ]

    async def _fake_derive(
        cases: list[EvalCase],
        cache: GoldCache,
        *,
        wdk_token: object = None,
    ) -> DeriveSummary:
        del wdk_token
        assert [c.name for c in cases] == ["gold-one"]
        seen_roots.append(cache.root)
        return outcomes.pop(0)

    monkeypatch.setattr(evals, "derive_golds", _fake_derive)
    assert (
        evals.main(
            [
                "derive-golds",
                "--sites",
                _QA,
                "--corpus",
                str(corpus_dir),
                "--out",
                str(cache_dir),
            ]
        )
        == 0
    )
    assert (
        evals.main(
            [
                "derive-golds",
                "--sites",
                _QA,
                "--corpus",
                str(corpus_dir),
                "--out",
                str(cache_dir),
            ]
        )
        == 1
    )
    assert seen_roots == [cache_dir, cache_dir]
