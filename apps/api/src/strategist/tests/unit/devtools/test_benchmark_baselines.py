"""Unit tests for benchmark baselines (do-nothing, single-search, no-tools)."""

from __future__ import annotations

import datetime
from types import SimpleNamespace

import pytest
from veupathdb.errors import WDKError
from veupathdb_mcp.catalog import ParameterInfo, SearchParametersResult

from strategist.devtools import benchmark_baselines
from strategist.devtools.benchmark_baselines import run_baseline_case
from strategist.evals.case import CaseProvenance, EvalCase, ExpectedOutcome, GatePlan
from strategist.evals.geneset import GoldGeneSet, GoldReading, GoldStepSpec


def _case(
    prompt: str = "Find Plasmodium falciparum 3D7 genes with signal peptides",
) -> EvalCase:
    return EvalCase(
        name="baseline-case",
        turns=[prompt],
        site_id="plasmodb",
        assistant_id="strategist",
        rationale="baseline check",
        expected=ExpectedOutcome(builds_strategy=True),
        gates=GatePlan(policy="auto"),
        provenance=CaseProvenance(
            site="plasmodb",
            assistant="strategist",
            origin="uat-flow",
            reference="uat/s1",
            added_at="2026-12-09",
        ),
    )


async def test_do_nothing_baseline_returns_empty_unbuilt_outcome() -> None:
    observed = await run_baseline_case(_case(), "do-nothing")
    assert observed.built_strategy is False
    assert observed.reply_text == ""
    assert observed.gene_ids is None


async def test_single_search_baseline_picks_top_hit_and_materializes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[GoldReading] = []

    async def _search(
        site_id: str,
        record_type: object,
        query: str,
        *,
        about: object,
        limit: int = 20,
    ) -> list[SimpleNamespace]:
        del site_id, record_type, query, about, limit
        return [
            SimpleNamespace(name="GenesWithSignalPeptide", record_type="transcript")
        ]

    async def _params(ctx: object) -> SearchParametersResult:
        del ctx
        return SearchParametersResult(
            search_name="GenesWithSignalPeptide",
            display_name="Signal Peptide",
            description=None,
            resolved_record_type="transcript",
            parameters=[
                ParameterInfo(
                    name="organism",
                    display_name="Organism",
                    type="multi-pick-vocabulary",
                    required=True,
                    is_visible=True,
                    help="",
                    site_set=False,
                    default_value='["Plasmodium falciparum 3D7"]',
                )
            ],
        )

    async def _site_build(site_id: str) -> str:
        del site_id
        return "72"

    async def _materialize(
        site_id: str, reading: GoldReading, target: object
    ) -> GoldGeneSet:
        del site_id, target
        captured.append(reading)
        return GoldGeneSet(
            case_name="baseline-case",
            reading_index=0,
            site_id="plasmodb",
            host="muharram.plasmodb.org",
            build="72",
            measured_on=datetime.date(2026, 12, 9),
            record_type="transcript",
            gene_ids=["PF3D7_01", "PF3D7_02"],
        )

    monkeypatch.setattr(benchmark_baselines, "search_for_searches", _search)
    monkeypatch.setattr(benchmark_baselines, "get_search_parameters", _params)
    monkeypatch.setattr(benchmark_baselines, "site_build", _site_build)
    monkeypatch.setattr(
        benchmark_baselines,
        "get_site",
        lambda site_id: SimpleNamespace(
            base_url="https://muharram.plasmodb.org/plasmo/service"
        ),
    )
    monkeypatch.setattr(benchmark_baselines, "materialize_reading", _materialize)

    observed = await run_baseline_case(_case(), "single-search")
    assert observed.built_strategy is True
    assert observed.structure == "GenesWithSignalPeptide"
    assert observed.root_count == 2
    assert observed.gene_ids == ["PF3D7_01", "PF3D7_02"]
    assert captured[0].tree.parameters == {"organism": '["Plasmodium falciparum 3D7"]'}


async def test_single_search_baseline_handles_wdk_refusal_as_unbuilt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _search(*args: object, **kwargs: object) -> list[SimpleNamespace]:
        del args, kwargs
        return [SimpleNamespace(name="BadSearch", record_type="transcript")]

    async def _params(ctx: object) -> SearchParametersResult:
        del ctx
        return SearchParametersResult(
            search_name="BadSearch",
            display_name="Bad",
            description=None,
            resolved_record_type="transcript",
            parameters=[],
        )

    async def _site_build(site_id: str) -> str:
        del site_id
        return "72"

    async def _materialize(*args: object, **kwargs: object) -> GoldGeneSet:
        del args, kwargs
        detail = "invalid params"
        raise WDKError(detail, status=422)

    monkeypatch.setattr(benchmark_baselines, "search_for_searches", _search)
    monkeypatch.setattr(benchmark_baselines, "get_search_parameters", _params)
    monkeypatch.setattr(benchmark_baselines, "site_build", _site_build)
    monkeypatch.setattr(
        benchmark_baselines,
        "get_site",
        lambda site_id: SimpleNamespace(
            base_url="https://muharram.plasmodb.org/plasmo/service"
        ),
    )
    monkeypatch.setattr(benchmark_baselines, "materialize_reading", _materialize)

    observed = await run_baseline_case(_case(), "single-search")
    assert observed.built_strategy is False
    assert observed.gene_ids is None


async def test_no_tools_baseline_materializes_structured_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reading = GoldReading(
        record_type="transcript",
        tree=GoldStepSpec(search_name="GenesWithSignalPeptide"),
    )

    async def _predict(case: EvalCase, model_id: str | None) -> GoldReading:
        del case, model_id
        return reading

    async def _site_build(site_id: str) -> str:
        del site_id
        return "72"

    async def _materialize(
        site_id: str, chosen: GoldReading, target: object
    ) -> GoldGeneSet:
        del site_id, target
        assert chosen == reading
        return GoldGeneSet(
            case_name="baseline-case",
            reading_index=0,
            site_id="plasmodb",
            host="muharram.plasmodb.org",
            build="72",
            measured_on=datetime.date(2026, 12, 9),
            record_type="transcript",
            gene_ids=["PF3D7_03"],
        )

    monkeypatch.setattr(benchmark_baselines, "_predict_reading", _predict)
    monkeypatch.setattr(benchmark_baselines, "site_build", _site_build)
    monkeypatch.setattr(
        benchmark_baselines,
        "get_site",
        lambda site_id: SimpleNamespace(
            base_url="https://muharram.plasmodb.org/plasmo/service"
        ),
    )
    monkeypatch.setattr(benchmark_baselines, "materialize_reading", _materialize)

    observed = await run_baseline_case(
        _case(), "no-tools", model_id="openai:gpt-6-luna"
    )
    assert observed.built_strategy is True
    assert observed.structure == "GenesWithSignalPeptide"
    assert observed.gene_ids == ["PF3D7_03"]
    assert observed.root_count == 1
