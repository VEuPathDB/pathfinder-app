"""Read gene exon/intron structure, genomic sequence, and JBrowse track coverage/junctions."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Sequence
from itertools import pairwise
from statistics import mean, median
from typing import Literal

from pydantic import BaseModel, ConfigDict
from veupathdb.errors import VEuPathDBError, WDKError
from veupathdb.jbrowse import (
    BIGWIG_MAX_REGION,
    BigWigReader,
    GenomeReader,
    JBrowseClient,
    JBrowseError,
    SubTrack,
    TabixReader,
    TrackConfig,
    get_jbrowse_client,
    parse_gff_line,
)
from veupathdb.wdk import get_site, get_strategy_api
from veupathdb_mcp.wdk import order_primary_key

from strategist.services.gene_records.read import (
    GENE_RECORD_TYPE,
    UnknownGeneRecordError,
    gene_record_type,
)
from strategist.services.genomics.models import (
    ExonSpan,
    GeneStructureSummary,
    IntronSpan,
    JunctionCountRow,
    TrackCoverageRow,
)

GENE_MODEL_TABLE = "GeneModelDump"
MAX_LOCUS_SEQUENCE_BASES = 50_000
_TRACK_CONCURRENCY = 6
_NOT_FOUND_STATUS = 404
_WANTED_ATTRIBUTES = ("organismAbbrev", "organism", "product", "chromosome")


class _ModelFeatureRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str = ""
    transcript_ids: str = ""
    sequence_id: str = ""
    strand: str = "."
    gm_start: int
    gm_end: int


def _normalize_strand(raw: str) -> Literal["+", "-", ".", "?"]:
    if raw == "+":
        return "+"
    if raw == "-":
        return "-"
    if raw == "?":
        return "?"
    return "."


def _build_spans(
    exons_raw: list[tuple[int, int]], introns_raw: list[tuple[int, int]]
) -> tuple[list[ExonSpan], list[IntronSpan]]:
    sorted_exons = sorted(dict.fromkeys(exons_raw))
    exons = [
        ExonSpan(index=idx, start=s, end=e, length=e - s + 1)
        for idx, (s, e) in enumerate(sorted_exons, start=1)
    ]
    if introns_raw:
        sorted_introns = sorted(dict.fromkeys(introns_raw))
    else:
        sorted_introns = [
            (prev_e + 1, next_s - 1)
            for (_, prev_e), (next_s, _) in pairwise(sorted_exons)
            if next_s - prev_e > 1
        ]
    introns = [
        IntronSpan(index=idx, start=s, end=e, length=e - s + 1)
        for idx, (s, e) in enumerate(sorted_introns, start=1)
    ]
    return exons, introns


def _parse_gene_model_table(
    rows: Sequence[object], requested_transcript: str | None
) -> tuple[
    str, str, Literal["+", "-", ".", "?"], list[ExonSpan], list[IntronSpan], list[str]
]:
    by_tx_exons: dict[str, list[tuple[int, int]]] = defaultdict(list)
    by_tx_introns: dict[str, list[tuple[int, int]]] = defaultdict(list)
    by_tx_meta: dict[str, tuple[str, Literal["+", "-", ".", "?"]]] = {}
    for raw in rows:
        feat = _ModelFeatureRow.model_validate(raw)
        tx_ids = [
            item.strip() for item in feat.transcript_ids.split(",") if item.strip()
        ]
        if not tx_ids:
            continue
        start, end = min(feat.gm_start, feat.gm_end), max(feat.gm_start, feat.gm_end)
        kind = feat.type.strip().casefold()
        for tx_id in tx_ids:
            by_tx_meta.setdefault(
                tx_id, (feat.sequence_id, _normalize_strand(feat.strand))
            )
            if kind == "exon":
                by_tx_exons[tx_id].append((start, end))
            elif kind == "intron":
                by_tx_introns[tx_id].append((start, end))
    available = sorted(by_tx_exons.keys() or by_tx_meta.keys())
    if not available:
        msg = "Gene record contains no exon or transcript rows in GeneModelDump."
        raise ValueError(msg)
    if requested_transcript is not None:
        if requested_transcript not in available:
            msg = (
                f"Transcript {requested_transcript!r} not found; "
                f"available: {', '.join(available)}."
            )
            raise ValueError(msg)
        chosen = requested_transcript
    else:
        chosen = max(
            available,
            key=lambda tx: (
                sum(e - s + 1 for s, e in by_tx_exons.get(tx, ())),
                tx,
            ),
        )
    seqid, strand = by_tx_meta[chosen]
    exons, introns = _build_spans(
        by_tx_exons.get(chosen, []), by_tx_introns.get(chosen, [])
    )
    if not exons:
        msg = f"Transcript {chosen!r} has no exon coordinates in GeneModelDump."
        raise ValueError(msg)
    return chosen, seqid, strand, exons, introns, available


async def read_gene_structure(
    site_id: str,
    gene_id: str,
    *,
    transcript_id: str | None = None,
) -> GeneStructureSummary:
    """Read a gene's organism abbreviation and exon/intron coordinates from WDK."""
    site = get_site(site_id)
    api = get_strategy_api(site_id)
    declared = await gene_record_type(api, site_id)
    try:
        record = await api.get_single_record(
            GENE_RECORD_TYPE,
            order_primary_key(
                [{"name": "source_id", "value": gene_id}],
                list(declared.primary_key_refs),
                {"project_id": site.project_id},
            ),
            attributes=[
                name for name in _WANTED_ATTRIBUTES if name in declared.attribute_names
            ],
            tables=[GENE_MODEL_TABLE],
        )
    except WDKError as refused:
        if refused.status != _NOT_FOUND_STATUS:
            raise
        raise UnknownGeneRecordError(site_id, gene_id) from refused

    abbrev = (record.attribute_text("organismAbbrev") or "").strip()
    if not abbrev:
        msg = f"Gene {gene_id!r} on {site_id} returned no organismAbbrev attribute."
        raise ValueError(msg)
    raw_table = record.tables.get(GENE_MODEL_TABLE)
    raw_rows: Sequence[object] = raw_table if isinstance(raw_table, list) else ()
    chosen, seqid, strand, exons, introns, available = _parse_gene_model_table(
        raw_rows, transcript_id
    )
    if not seqid:
        seqid = (record.attribute_text("chromosome") or "").strip()
    return GeneStructureSummary(
        site_id=site_id,
        gene_id=gene_id,
        transcript_id=chosen,
        organism_abbrev=abbrev,
        organism=record.attribute_text("organism"),
        product=record.attribute_text("product"),
        seqid=seqid,
        strand=strand,
        start=exons[0].start,
        end=exons[-1].end,
        exons=exons,
        introns=introns,
        available_transcripts=available,
    )


async def read_locus_sequence(
    site_id: str,
    abbrev: str,
    seqid: str,
    start: int,
    end: int,
) -> tuple[int, int, str]:
    """Read 1-based inclusive DNA sequence from JBrowse, capped at 50 kb."""
    if start < 1 or end < start:
        msg = f"Invalid genomic interval {seqid}:{start}-{end}."
        raise ValueError(msg)
    if end - start + 1 > MAX_LOCUS_SEQUENCE_BASES:
        msg = (
            f"Requested window {seqid}:{start}-{end} exceeds "
            f"{MAX_LOCUS_SEQUENCE_BASES:,} bp limit."
        )
        raise ValueError(msg)
    reader = GenomeReader(get_jbrowse_client(site_id))
    window = await reader.window(abbrev, seqid, start, end)
    actual_end = window.start + len(window.sequence) - 1
    return window.start, actual_end, window.sequence


def _region_values(
    depths: list[float], locus_start: int, spans: list[ExonSpan] | list[IntronSpan]
) -> list[float]:
    values: list[float] = []
    limit = len(depths)
    for span in spans:
        lo = max(0, span.start - locus_start)
        hi = min(limit, span.end - locus_start + 1)
        if lo < hi:
            values.extend(depths[lo:hi])
    return values


def _failed_coverage_row(
    track_label: str, subtrack_name: str, error_text: str
) -> TrackCoverageRow:
    return TrackCoverageRow(
        track_label=track_label,
        subtrack_name=subtrack_name,
        error=error_text,
    )


def _failed_junction_row(track_label: str, error_text: str) -> JunctionCountRow:
    return JunctionCountRow(track_label=track_label, error=error_text)


def _summarize_coverage(
    track_label: str,
    subtrack_name: str,
    depths: list[float],
    structure: GeneStructureSummary,
) -> TrackCoverageRow:
    exon_vals = _region_values(depths, structure.start, structure.exons)
    intron_vals = _region_values(depths, structure.start, structure.introns)
    exon_med = round(median(exon_vals), 3) if exon_vals else None
    intron_med = round(median(intron_vals), 3) if intron_vals else None
    ir_ratio = (
        round(intron_med / exon_med, 4)
        if exon_med is not None and exon_med > 0 and intron_med is not None
        else None
    )
    return TrackCoverageRow(
        track_label=track_label,
        subtrack_name=subtrack_name,
        exon_mean_depth=round(mean(exon_vals), 3) if exon_vals else None,
        exon_median_depth=exon_med,
        intron_mean_depth=round(mean(intron_vals), 3) if intron_vals else None,
        intron_median_depth=intron_med,
        ir_ratio=ir_ratio,
    )


def _matches_query(text: str, query: str) -> bool:
    needle = query.strip().casefold()
    return not needle or needle in text.casefold()


async def _read_one_coverage(
    client: JBrowseClient,
    sem: asyncio.Semaphore,
    track: TrackConfig,
    sub: SubTrack,
    structure: GeneStructureSummary,
) -> TrackCoverageRow:
    label = track.key or track.label
    if structure.end - structure.start + 1 > BIGWIG_MAX_REGION:
        return _failed_coverage_row(
            label,
            sub.name,
            f"Gene span exceeds BIGWIG_MAX_REGION ({BIGWIG_MAX_REGION:,} bp)",
        )
    async with sem:
        try:
            depths = await BigWigReader(client, sub.data_path).depth(
                structure.seqid, structure.start, structure.end
            )
        except (JBrowseError, VEuPathDBError, OSError) as exc:
            return _failed_coverage_row(label, sub.name, str(exc))
    return _summarize_coverage(label, sub.name, depths, structure)


async def _read_one_junction(
    client: JBrowseClient,
    sem: asyncio.Semaphore,
    track: TrackConfig,
    structure: GeneStructureSummary,
    intron_index: dict[tuple[int, int], str],
) -> JunctionCountRow:
    label = track.key or track.label
    async with sem:
        try:
            lines = await TabixReader(client).lines(
                track, structure.seqid, structure.start, structure.end
            )
        except (JBrowseError, VEuPathDBError, OSError) as exc:
            return _failed_junction_row(label, str(exc))
    total_reads = 0.0
    total_count = 0
    matched: dict[str, float] = {}
    for line in lines:
        if not line or line.startswith("#"):
            continue
        try:
            feat = parse_gff_line(line)
        except JBrowseError as exc:
            return _failed_junction_row(label, str(exc))
        score = feat.score if feat.score is not None else 1.0
        total_count += 1
        total_reads += score
        name = intron_index.get((feat.start, feat.end))
        if name is not None:
            matched[name] = round(matched.get(name, 0.0) + score, 2)
    return JunctionCountRow(
        track_label=label,
        total_junctions_in_locus=total_count,
        total_junction_reads=round(total_reads, 2),
        matched_intron_reads=matched,
    )


async def read_locus_tracks(
    site_id: str,
    abbrev: str,
    structure: GeneStructureSummary,
    *,
    track_query: str = "",
    include_junctions: bool = True,
    max_tracks: int = 20,
) -> tuple[list[TrackCoverageRow], list[JunctionCountRow], int, bool]:
    """Read BigWig exon/intron coverage and Tabix splice-junction counts for a gene."""
    client = get_jbrowse_client(site_id)
    sem = asyncio.Semaphore(_TRACK_CONCURRENCY)
    cov_tracks = await client.coverage_tracks(abbrev)
    candidates: list[tuple[TrackConfig, SubTrack]] = []
    for track in cov_tracks:
        for sub in track.subtracks():
            searchable = f"{track.label} {track.key} {sub.name}"
            if _matches_query(searchable, track_query):
                candidates.append((track, sub))
    total_matched = len(candidates)
    truncated = total_matched > max_tracks
    chosen = candidates[:max_tracks]
    cov_rows = list(
        await asyncio.gather(
            *(
                _read_one_coverage(client, sem, track, sub, structure)
                for track, sub in chosen
            )
        )
    )
    junc_rows: list[JunctionCountRow] = []
    if include_junctions:
        junc_candidates = [
            track
            for track in await client.junction_tracks(abbrev)
            if _matches_query(f"{track.label} {track.key}", track_query)
        ][:max_tracks]
        intron_index = {
            (i.start, i.end): f"intron_{i.index}" for i in structure.introns
        }
        junc_rows = list(
            await asyncio.gather(
                *(
                    _read_one_junction(client, sem, track, structure, intron_index)
                    for track in junc_candidates
                )
            )
        )
    return cov_rows, junc_rows, total_matched, truncated
