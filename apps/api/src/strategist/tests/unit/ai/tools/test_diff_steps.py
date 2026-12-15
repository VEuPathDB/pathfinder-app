"""Tests for diff_steps and batch read_genes tools."""

from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.parameters import StringValue, VocabOption, entries_or_refusal
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree
from veupathdb.errors import WDKError
from veupathdb.wdk.ai_expression import AiExpressionStatus, AiExpressionSummary
from veupathdb_mcp.gene_lookup import GeneResult, GeneSearchResult
from veupathdb_mcp.wdk import GeneExpressionSummary

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import diff_steps as diff_mod
from strategist.ai.tools.standalone import gene as gene_mod
from strategist.ai.tools.standalone import record_reads
from strategist.ai.tools.standalone.diff_steps import StepDiffResult, diff_steps
from strategist.ai.tools.standalone.gene import ReadGenesResult, read_genes
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.refusal import Check, RefusalKey
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftSampleRecord,
    DraftStepSummary,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.gene_records import read as gene_read
from strategist.services.gene_records.read import GeneRecordSummary
from strategist.services.gene_sets.step_genes import StepIds
from strategist.services.strategies.sync_state import WDKSyncState
from strategist.tests._support.run_context import lead_run_context


def _seed_draft(
    ctx: RunContext[LeadDeps], handle: str, label: str, gene_ids: list[str]
) -> None:
    samples = {
        gid: DraftSampleRecord(
            gene_id=gid,
            product=f"product {gid}",
            organism="Plasmodium falciparum 3D7",
        )
        for gid in gene_ids
    }
    summary = DraftStepSummary(
        handle=handle,
        kind="leaf",
        label=label,
        search_name="GenesByText",
        record_type=TRANSCRIPT_RECORD_CLASS,
        total_count=len(gene_ids),
        sample_genes=list(samples.values()),
    )
    ctx.deps.drafts.add(
        DraftEntry(
            summary=summary,
            ast=StrategyStepNode(
                id=handle,
                search_name="GenesByText",
                display_name=label,
                parameters={"text_expression": StringValue(value=label)},
            ),
            record_keys=frozenset((gid,) for gid in gene_ids),
            gene_ids=frozenset(gene_ids),
            samples_by_id=samples,
        )
    )


async def test_diff_steps_computes_exact_sets_jaccard_and_samples() -> None:
    ctx = lead_run_context()
    _seed_draft(ctx, "d1", "Set A", ["G1", "G2", "G3"])
    _seed_draft(ctx, "d2", "Set B", ["G2", "G3", "G4"])

    out = await diff_steps(ctx, "d1", "d2", sample_limit=2)
    payload = out.return_value
    assert isinstance(payload, StepDiffResult)
    assert payload.overlap_count == 2
    assert payload.only_a_count == 1
    assert payload.only_b_count == 1
    assert payload.jaccard == 0.5
    assert [s.gene_id for s in payload.overlap_samples] == ["G2", "G3"]
    assert [s.gene_id for s in payload.only_a_samples] == ["G1"]
    assert [s.gene_id for s in payload.only_b_samples] == ["G4"]

    zero_out = await diff_steps(ctx, "d1", "d2", sample_limit=0)
    assert isinstance(zero_out.return_value, StepDiffResult)
    assert zero_out.return_value.overlap_samples == []


async def test_diff_steps_between_draft_and_built_wdk_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = StrategyGraph("g1", "Saved Set", "plasmodb")
    graph.steps = flatten_tree(
        StrategyStepNode(id="step_a", search_name="GenesByText", display_name="Saved")
    )
    graph.recompute_roots()
    session = StrategySession(site_id="plasmodb")
    session.sync_state = WDKSyncState(
        wdk_step_ids={"step_a": 505}, step_counts={"step_a": 2}
    )
    session.add_graph(graph)
    ctx = lead_run_context(strategy_session=session)
    _seed_draft(ctx, "d1", "Draft A", ["G1", "G2"])

    async def _fake_ids(_site: str, step_id: int, *, limit: int) -> StepIds:
        del limit
        assert step_id == 505
        return StepIds(gene_ids=["G2", "G3"], total=2)

    async def _fake_fetch(
        _site: str, _rtype: str, gene_ids: list[str]
    ) -> dict[str, DraftSampleRecord]:
        return {
            gid: DraftSampleRecord(gene_id=gid, product=f"fetched {gid}")
            for gid in gene_ids
        }

    monkeypatch.setattr(diff_mod, "first_step_gene_ids", _fake_ids)
    monkeypatch.setattr(diff_mod, "fetch_samples", _fake_fetch)

    out = await diff_steps(ctx, "d1", 505)
    payload = out.return_value
    assert isinstance(payload, StepDiffResult)
    assert payload.overlap_count == 1
    assert payload.only_a_count == 1
    assert payload.only_b_count == 1
    assert [s.gene_id for s in payload.only_b_samples] == ["G3"]


async def test_diff_steps_refuses_identical_or_unknown_refs() -> None:
    ctx = lead_run_context()
    _seed_draft(ctx, "d1", "Draft A", ["G1"])

    with pytest.raises(ModelRetry, match="two distinct"):
        await diff_steps(ctx, "d1", "d1")

    with pytest.raises(ModelRetry, match="Unknown draft handle"):
        await diff_steps(ctx, "d1", "d999")


def _gene_summary(gene_id: str) -> GeneRecordSummary:
    return GeneRecordSummary(
        site_id="plasmodb",
        record_url=f"https://qa.plasmodb.org/plasmo/app/record/gene/{gene_id}",
        gene_id=gene_id,
        organism="Plasmodium falciparum 3D7",
        product=f"product {gene_id}",
    )


async def test_read_genes_batches_dedups_and_handles_partial_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []

    async def _fake_read(
        _site: str,
        gene_id: str,
        *,
        ortholog_organism: str | None = None,
        about: object = None,
    ) -> GeneRecordSummary:
        del ortholog_organism, about
        seen.append(gene_id)
        if gene_id == "BAD":
            msg = "Not found"
            raise WDKError(msg, status=404)
        return _gene_summary(gene_id)

    async def _fake_expr(_site: str, gene_id: str) -> GeneExpressionSummary:
        return GeneExpressionSummary(
            gene_id=gene_id,
            site_id="plasmodb",
            result_status=AiExpressionStatus.PRESENT,
            summary=AiExpressionSummary(headline="Gametocyte enriched"),
        )

    monkeypatch.setattr(gene_read, "read_gene_record", _fake_read)
    monkeypatch.setattr(gene_mod, "get_gene_expression_summary", _fake_expr)

    ctx = lead_run_context()
    out = await read_genes(
        ctx,
        gene_ids=["PF3D7_0100100", "BAD", "PF3D7_0100100"],
        include_expression=True,
    )
    payload = out.return_value
    assert isinstance(payload, ReadGenesResult)
    assert payload.mode == "records"
    assert seen == ["PF3D7_0100100", "BAD"]
    assert len(payload.records) == 2
    assert payload.records[0].gene_id == "PF3D7_0100100"
    assert payload.records[0].expression is not None
    assert payload.records[0].expression.summary is not None
    assert payload.records[0].expression.summary.headline == "Gametocyte enriched"
    assert payload.records[1].gene_id == "BAD"
    assert payload.records[1].record is None
    assert payload.records[1].error is not None

    with pytest.raises(ModelRetry, match="None of the requested genes"):
        await read_genes(ctx, gene_ids=["BAD"])


async def test_read_genes_lookup_mode_and_conflict_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fake_lookup(
        _site: str,
        query: str,
        *,
        organism: str | None = None,
        limit: int = 10,
        about: object = None,
    ) -> GeneSearchResult:
        del organism, limit, about
        return GeneSearchResult(
            total_count=1,
            records=[
                GeneResult(
                    gene_id="PF3D7_1031000",
                    product="Pfs25",
                    organism="Plasmodium falciparum 3D7",
                )
            ],
        )

    monkeypatch.setattr(gene_mod, "lookup_genes_by_text", _fake_lookup)
    ctx = lead_run_context()

    out = await read_genes(ctx, query="Pfs25")
    assert isinstance(out.return_value, ReadGenesResult)
    assert out.return_value.mode == "lookup"
    assert out.return_value.search is not None
    assert out.return_value.search.records[0].gene_id == "PF3D7_1031000"

    with pytest.raises(ModelRetry, match="not both"):
        await read_genes(ctx, gene_ids=["PF3D7_1031000"], query="Pfs25")


async def test_list_columns_and_read_records_mode_validation() -> None:
    ctx = lead_run_context()

    with pytest.raises(ModelRetry, match="not both"):
        await record_reads.list_columns(ctx, wdk_step_id=10, record_type="transcript")

    with pytest.raises(ModelRetry, match="Pass either wdk_step_id or record_type"):
        await record_reads.list_columns(ctx)


async def test_read_genes_turns_vocabulary_entry_error_into_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _bad_organism(
        _site: str,
        query: str,
        *,
        organism: str | None = None,
        limit: int = 10,
        about: object = None,
    ) -> GeneSearchResult:
        del query, limit, about
        entries_or_refusal(
            "organism",
            [
                VocabOption(
                    value="Plasmodium falciparum 3D7",
                    display="Plasmodium falciparum 3D7",
                ),
                VocabOption(
                    value="Plasmodium falciparum Dd2",
                    display="Plasmodium falciparum Dd2",
                ),
            ],
            [organism or ""],
        )
        return GeneSearchResult(records=[], total_count=0)

    monkeypatch.setattr(gene_mod, "lookup_genes_by_text", _bad_organism)
    ctx = lead_run_context()

    with pytest.raises(ProblemsRefusal) as caught:
        await read_genes(ctx, query="AMA1", organism="Plasmodium falciparum")

    assert "Plasmodium falciparum 3D7" in str(caught.value)
    assert caught.value.closing == "Nothing was read."
    assert [problem.key for problem in caught.value.problems.found] == [
        RefusalKey(check=Check.STATED_VALUE, parameter="organism")
    ]
