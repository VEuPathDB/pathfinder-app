"""Unit tests for read_genomic_locus and survey_genomic_tracks tools."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from pydantic_ai import UploadedFile

from strategist.ai.tools.standalone import (
    genomic_locus,
    genomic_tracks,
    sandbox_staging,
)
from strategist.services.genomics.models import (
    ExonSpan,
    GeneStructureSummary,
    GenomicLocusResult,
    IntronSpan,
    JunctionCountRow,
    TrackCoverageRow,
)
from strategist.services.genomics.tracks import TrackSurveyEntry, TrackSurveyResult
from strategist.tests._support.run_context import lead_run_context


def _uploaded(filename: str) -> UploadedFile:
    return UploadedFile(
        file_id="file_genomics",
        provider_name="openai",
        identifier=filename,
        media_type="text/tab-separated-values",
    )


async def test_read_genomic_locus_inline_and_to_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    structure = GeneStructureSummary(
        site_id="toxodb",
        gene_id="TGME49_000100",
        transcript_id="t1",
        organism_abbrev="tgonME49",
        seqid="chrI",
        start=100,
        end=200,
        exons=[ExonSpan(index=1, start=100, end=140, length=41)],
        introns=[IntronSpan(index=1, start=141, end=160, length=20)],
    )
    cov = [
        TrackCoverageRow(
            track_label="MORC",
            subtrack_name="48h",
            exon_mean_depth=100.0,
            exon_median_depth=90.0,
            intron_mean_depth=45.0,
            intron_median_depth=45.0,
            ir_ratio=0.5,
        )
    ]
    junc = [
        JunctionCountRow(
            track_label="MORC_junc",
            total_junctions_in_locus=1,
            total_junction_reads=0.0,
            matched_intron_reads={},
        )
    ]
    monkeypatch.setattr(
        genomic_locus, "read_gene_structure", AsyncMock(return_value=structure)
    )
    monkeypatch.setattr(
        genomic_locus,
        "read_locus_sequence",
        AsyncMock(return_value=(100, 103, "ACGT")),
    )
    monkeypatch.setattr(
        genomic_locus,
        "read_locus_tracks",
        AsyncMock(return_value=(cov, junc, 1, False)),
    )
    monkeypatch.setattr(
        sandbox_staging,
        "upload_sandbox_file",
        AsyncMock(return_value=_uploaded("locus_TGME49_000100.tsv")),
    )

    ctx = lead_run_context(site_id="toxodb")
    inline = await genomic_locus.read_genomic_locus(
        ctx, "TGME49_000100", include_sequence=True
    )
    assert isinstance(inline.return_value, GenomicLocusResult)
    assert inline.return_value.sequence == "ACGT"
    assert inline.return_value.coverage_tracks[0].ir_ratio == 0.5

    ctx.deps.state.code_execution_enabled = True
    staged = await genomic_locus.read_genomic_locus(
        ctx, "TGME49_000100", to_sandbox=True
    )
    assert isinstance(staged.return_value, sandbox_staging.StagedTableResult)
    assert staged.return_value.filename == "locus_TGME49_000100.tsv"
    assert staged.return_value.row_count == 1


async def test_survey_genomic_tracks_inline_and_to_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    survey = TrackSurveyResult(
        site_id="hostdb",
        organism="Homo sapiens",
        organism_abbrev="hsapREF",
        total_subtracks_indexed=1,
        total_matching=1,
        tracks=[
            TrackSurveyEntry(
                track_label="RNAseq",
                subtrack_name="Deepest",
                bases_covered=1_000_000,
                mean_depth=123.4,
                max_value=999.0,
                min_value=0.0,
                sum_data=123_400_000.0,
            )
        ],
    )
    monkeypatch.setattr(
        genomic_tracks, "survey_organism_tracks", AsyncMock(return_value=survey)
    )
    monkeypatch.setattr(
        sandbox_staging,
        "upload_sandbox_file",
        AsyncMock(return_value=_uploaded("tracks_hsapREF.tsv")),
    )

    ctx = lead_run_context(site_id="hostdb")
    inline = await genomic_tracks.survey_genomic_tracks(ctx, "Homo sapiens")
    assert isinstance(inline.return_value, TrackSurveyResult)
    assert inline.return_value.tracks[0].mean_depth == 123.4

    ctx.deps.state.code_execution_enabled = True
    staged = await genomic_tracks.survey_genomic_tracks(
        ctx, "Homo sapiens", to_sandbox=True
    )
    assert isinstance(staged.return_value, sandbox_staging.StagedTableResult)
    assert staged.return_value.filename == "tracks_hsapREF.tsv"
    assert staged.return_value.row_count == 1
