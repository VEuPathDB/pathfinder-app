"""Typed Pydantic models for gene structure, sequence, and JBrowse track reads."""

from __future__ import annotations

from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field


class ExonSpan(CamelModel):
    """One 1-based inclusive exon interval of a transcript."""

    model_config = ConfigDict(frozen=True)

    index: int
    start: int
    end: int
    length: int


class IntronSpan(CamelModel):
    """One 1-based inclusive intron interval between adjacent exons."""

    model_config = ConfigDict(frozen=True)

    index: int
    start: int
    end: int
    length: int


class GeneStructureSummary(CamelModel):
    """Parsed primary (or selected) transcript model for a gene record."""

    model_config = ConfigDict(frozen=True)

    site_id: str
    gene_id: str
    transcript_id: str
    organism_abbrev: str
    organism: str | None = None
    product: str | None = None
    seqid: str
    strand: Literal["+", "-", ".", "?"] = "."
    start: int
    end: int
    exons: list[ExonSpan] = Field(default_factory=list)
    introns: list[IntronSpan] = Field(default_factory=list)
    available_transcripts: list[str] = Field(default_factory=list)


class TrackCoverageRow(CamelModel):
    """Exon and intron read-depth summary for one BigWig subtrack over a gene."""

    model_config = ConfigDict(frozen=True)

    track_label: str
    subtrack_name: str
    exon_mean_depth: float | None = None
    exon_median_depth: float | None = None
    intron_mean_depth: float | None = None
    intron_median_depth: float | None = None
    ir_ratio: float | None = None
    error: str | None = None


class JunctionCountRow(CamelModel):
    """RNA-seq splice-junction read counts summarized from one Tabix track."""

    model_config = ConfigDict(frozen=True)

    track_label: str
    total_junctions_in_locus: int | None = None
    total_junction_reads: float | None = None
    matched_intron_reads: dict[str, float] = Field(default_factory=dict)
    error: str | None = None


class GenomicLocusResult(CamelModel):
    """Combined gene model, optional DNA sequence, coverage, and splice junctions."""

    model_config = ConfigDict(frozen=True)

    structure: GeneStructureSummary
    sequence_start: int | None = None
    sequence_end: int | None = None
    sequence: str | None = None
    coverage_tracks: list[TrackCoverageRow] = Field(default_factory=list)
    junction_tracks: list[JunctionCountRow] = Field(default_factory=list)
    total_coverage_subtracks_matched: int = 0
    truncated_coverage_tracks: bool = False
