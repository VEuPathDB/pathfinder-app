"""Read a gene's exon/intron model, sequence, and JBrowse RNA-seq coverage/junctions."""

from __future__ import annotations

import csv
import io
from typing import Annotated

from assistant_core.graph.tool_summary import with_summary
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import VEuPathDBError
from veupathdb.jbrowse import JBrowseError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._sandbox_tsv_collect import CollectedTsv
from strategist.ai.tools.standalone.sandbox_staging import (
    StagedTableResult,
    check_staging_allowed,
    mount_tsv_for_sandbox,
    safe_tsv_filename,
)
from strategist.services.gene_records.read import UnknownGeneRecordError
from strategist.services.genomics.locus import (
    MAX_LOCUS_SEQUENCE_BASES,
    read_gene_structure,
    read_locus_sequence,
    read_locus_tracks,
)
from strategist.services.genomics.models import GenomicLocusResult

_MAX_PREVIEW_LINES = 6


def _locus_tsv(result: GenomicLocusResult) -> CollectedTsv:
    header = [
        "track_label",
        "subtrack_name",
        "exon_mean_depth",
        "exon_median_depth",
        "intron_mean_depth",
        "intron_median_depth",
        "ir_ratio",
        "error",
    ]
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    previews = ["\t".join(header)]
    for row in result.coverage_tracks:
        cells = [
            row.track_label,
            row.subtrack_name,
            "" if row.exon_mean_depth is None else str(row.exon_mean_depth),
            "" if row.exon_median_depth is None else str(row.exon_median_depth),
            "" if row.intron_mean_depth is None else str(row.intron_mean_depth),
            "" if row.intron_median_depth is None else str(row.intron_median_depth),
            "" if row.ir_ratio is None else str(row.ir_ratio),
            row.error or "",
        ]
        writer.writerow(cells)
        if len(previews) < _MAX_PREVIEW_LINES:
            previews.append("\t".join(cells[:_MAX_PREVIEW_LINES]))
    return CollectedTsv(
        data=buf.getvalue().encode("utf-8"),
        header=header,
        row_count=len(result.coverage_tracks),
        total_records=result.total_coverage_subtracks_matched,
        truncated=result.truncated_coverage_tracks,
        reason=(
            f"Capped at {len(result.coverage_tracks)} of "
            f"{result.total_coverage_subtracks_matched} matching subtracks"
            if result.truncated_coverage_tracks
            else None
        ),
        previews=previews,
    )


async def read_genomic_locus(
    ctx: RunContext[LeadDeps],
    gene_id: Annotated[str, Field(min_length=1)],
    *,
    transcript_id: str | None = None,
    include_sequence: bool = False,
    flank_bp: Annotated[int, Field(ge=0, le=10_000)] = 0,
    track_query: str = "",
    include_junctions: bool = True,
    max_tracks: Annotated[int, Field(ge=1, le=60)] = 15,
    to_sandbox: bool = False,
) -> ToolReturn[GenomicLocusResult | StagedTableResult]:
    """Read a gene's exon/intron coordinates, optional DNA sequence, and JBrowse tracks.

    Returns parsed exon and intron intervals, BigWig exon/intron read depths and
    intron-retention ratios (``irRatio``), and Tabix splice-junction counts.
    Pass ``track_query`` to filter tracks by substring and ``to_sandbox=True`` to
    mount the per-track coverage table as a TSV in Python code execution.
    """
    if to_sandbox:
        check_staging_allowed(ctx, ())
    site_id = ctx.deps.site_id
    try:
        structure = await read_gene_structure(
            site_id, gene_id.strip(), transcript_id=transcript_id
        )
    except (UnknownGeneRecordError, ValueError) as exc:
        raise ModelRetry(str(exc)) from exc

    seq_start: int | None = None
    seq_end: int | None = None
    sequence: str | None = None
    if include_sequence:
        req_start = max(1, structure.start - flank_bp)
        req_end = structure.end + flank_bp
        if req_end - req_start + 1 > MAX_LOCUS_SEQUENCE_BASES:
            msg = (
                f"Sequence window exceeds {MAX_LOCUS_SEQUENCE_BASES:,} bp; "
                "reduce flank_bp or set include_sequence=False."
            )
            raise ModelRetry(msg)
        try:
            seq_start, seq_end, sequence = await read_locus_sequence(
                site_id, structure.organism_abbrev, structure.seqid, req_start, req_end
            )
        except (JBrowseError, VEuPathDBError, ValueError) as exc:
            raise ModelRetry(str(exc)) from exc

    try:
        cov_rows, junc_rows, total_matched, truncated = await read_locus_tracks(
            site_id,
            structure.organism_abbrev,
            structure,
            track_query=track_query,
            include_junctions=include_junctions,
            max_tracks=max_tracks,
        )
    except (JBrowseError, VEuPathDBError, OSError) as exc:
        raise ModelRetry(str(exc)) from exc

    result = GenomicLocusResult(
        structure=structure,
        sequence_start=seq_start,
        sequence_end=seq_end,
        sequence=sequence,
        coverage_tracks=cov_rows,
        junction_tracks=junc_rows,
        total_coverage_subtracks_matched=total_matched,
        truncated_coverage_tracks=truncated,
    )
    if to_sandbox:
        staged = await mount_tsv_for_sandbox(
            ctx,
            filename=safe_tsv_filename(f"locus_{structure.gene_id}"),
            collected=_locus_tsv(result),
            source=f"locus:{structure.gene_id}",
            site_id=site_id,
            rehydrate_hint=(
                f"read_genomic_locus(gene_id={structure.gene_id!r}, "
                f"track_query={track_query!r}, max_tracks={max_tracks}, to_sandbox=True)"
            ),
        )
        return with_summary(
            staged,
            action=f"Staged locus coverage for {structure.gene_id}",
            result=f"{staged.row_count} tracks ({staged.byte_size:,} B)",
            ctx=ctx,
            status="warn" if truncated else "ok",
        )
    return with_summary(
        result,
        action=f"Read genomic locus for {structure.gene_id}",
        result=(
            f"{len(structure.exons)} exons, {len(structure.introns)} introns, "
            f"{len(cov_rows)} coverage tracks"
        ),
        ctx=ctx,
        status="warn" if truncated else "ok",
    )
