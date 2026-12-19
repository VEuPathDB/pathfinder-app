"""Extract and group genomic locus coordinates for step genome view."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Final, Literal
from uuid import UUID

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb import strip_html_tags
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKRecordInstance, get_strategy_api
from veupathdb_mcp.wdk import view_filters_for

from strategist.persistence.repositories import ConversationRepository
from strategist.services.conversations.step_genome_summary import (
    GENOME_SUMMARY_REPORTS,
    GenomeFeature,
    GenomeRegion,
    GenomeSequence,
    parse_wdk_genome_summary,
)
from strategist.services.conversations.step_results import (
    record_link,
    resolve_step,
)

GENOME_VIEW_CAP: Final = 500
_LOCATION_RE: Final = re.compile(
    r"^(?P<seq>[^:\s]+)\s*:\s*(?P<start>[\d,]+)\s*(?:-|\.\.)\s*(?P<end>[\d,]+)"
    r"(?:\s*\((?P<strand>[+-]|forward|reverse)\))?",
    re.IGNORECASE,
)
_NATURAL_CHUNK_RE: Final = re.compile(r"(\d+)")
_FALLBACK_STATUSES: Final = frozenset({400, 404, 422})
_GENOMIC_CANDIDATES: Final[tuple[str, ...]] = (
    "organism",
    "chromosome",
    "sequence_id",
    "gene_location_text",
    "location_text",
    "start_min",
    "end_max",
    "strand",
    "gene_name",
    "gene_product",
    "product",
)


class GenomeLocus(CamelModel):
    model_config = ConfigDict(frozen=True)

    id: str
    url: str | None
    gene_name: str | None = None
    product: str | None = None
    organism: str | None = None
    chromosome: str
    start: int
    end: int
    strand: Literal["+", "-"] | None = None


class ChromosomeGroup(CamelModel):
    model_config = ConfigDict(frozen=True)

    chromosome: str
    organism: str | None = None
    max_end: int
    loci: list[GenomeLocus]


class StepGenomeViewResponse(CamelModel):
    model_config = ConfigDict(frozen=True)

    wdk_step_id: int
    step_name: str
    record_class: str | None
    site_id: str
    supported: bool
    unsupported_reason: str | None = None
    total_records: int
    sampled_records: int
    mapped_loci: int
    truncated: bool
    display_limit_exceeded: bool = False
    max_length: int = 0
    wdk_url: str | None = None
    chromosomes: list[ChromosomeGroup]
    sequences: list[GenomeSequence] = Field(default_factory=list)


def _parse_int(value: str | None) -> int | None:
    if not value:
        return None
    cleaned = value.replace(",", "").strip()
    return int(cleaned) if cleaned.isascii() and cleaned.isdigit() else None


def _normalize_strand(value: str | None) -> Literal["+", "-"] | None:
    if not value:
        return None
    lowered = value.strip().lower()
    if lowered in {"+", "1", "forward", "fwd"}:
        return "+"
    if lowered in {"-", "-1", "reverse", "rev"}:
        return "-"
    return None


def _natural_key(label: str) -> tuple[tuple[int, int | str], ...]:
    parts = _NATURAL_CHUNK_RE.split(label)
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in parts
        if part
    )


def _first_present(record: WDKRecordInstance, names: tuple[str, ...]) -> str | None:
    for name in names:
        raw = record.attribute_text(name)
        if raw is None:
            continue
        cleaned = strip_html_tags(raw).strip()
        if cleaned:
            return cleaned
    return None


def _extract_locus(
    site_id: str,
    record_class: str,
    record: WDKRecordInstance,
) -> GenomeLocus | None:
    chromosome = _first_present(record, ("chromosome", "sequence_id"))
    start = _parse_int(_first_present(record, ("start_min",)))
    end = _parse_int(_first_present(record, ("end_max",)))
    strand = _normalize_strand(_first_present(record, ("strand",)))

    location_text = _first_present(record, ("gene_location_text", "location_text"))
    if location_text and (chromosome is None or start is None or end is None):
        match = _LOCATION_RE.match(location_text)
        if match:
            chromosome = chromosome or match.group("seq")
            start = start if start is not None else _parse_int(match.group("start"))
            end = end if end is not None else _parse_int(match.group("end"))
            strand = strand or _normalize_strand(match.group("strand"))

    if not chromosome or start is None or end is None:
        return None
    lo, hi = (start, end) if start <= end else (end, start)
    record_id = record.display_name
    return GenomeLocus(
        id=record_id,
        url=record_link(site_id, record_class, record_id),
        gene_name=_first_present(record, ("gene_name",)),
        product=_first_present(record, ("gene_product", "product")),
        organism=_first_present(record, ("organism",)),
        chromosome=chromosome,
        start=lo,
        end=hi,
        strand=strand,
    )


def group_loci_by_chromosome(loci: list[GenomeLocus]) -> list[ChromosomeGroup]:
    grouped: dict[tuple[str | None, str], list[GenomeLocus]] = defaultdict(list)
    for locus in loci:
        grouped[(locus.organism, locus.chromosome)].append(locus)
    chromosomes: list[ChromosomeGroup] = []
    for (organism, chrom), items in grouped.items():
        ordered = sorted(items, key=lambda item: (item.start, item.end, item.id))
        chromosomes.append(
            ChromosomeGroup(
                chromosome=chrom,
                organism=organism,
                max_end=max(item.end for item in ordered),
                loci=ordered,
            )
        )
    chromosomes.sort(
        key=lambda group: (
            _natural_key(group.organism or ""),
            _natural_key(group.chromosome),
        )
    )
    return chromosomes


def _chromosomes_to_sequences(
    site_id: str, chromosomes: list[ChromosomeGroup]
) -> tuple[int, list[GenomeSequence]]:
    """Project fallback chromosome groups into VEuPathDB GenomeSequence shape."""
    max_len = max((group.max_end for group in chromosomes), default=0)
    if max_len <= 0:
        return (0, [])
    sequences: list[GenomeSequence] = []
    for group in chromosomes:
        seq_pct = round((group.max_end / max_len) * 100.0, 3)
        regions: list[GenomeRegion] = []
        for idx, locus in enumerate(group.loci):
            is_fwd = locus.strand != "-"
            pct_start = round((locus.start / max_len) * 100.0, 3)
            pct_len = round((max(1, locus.end - locus.start) / max_len) * 100.0, 3)
            feat = GenomeFeature(
                source_id=locus.id,
                url=locus.url,
                is_forward=is_fwd,
                sequence_id=group.chromosome,
                start=locus.start,
                end=locus.end,
                percent_start=pct_start,
                percent_length=pct_len,
                context="",
                description=locus.product or locus.gene_name or "",
            )
            regions.append(
                GenomeRegion(
                    id=f"{group.chromosome}:{idx}:{locus.start}-{locus.end}",
                    is_forward=is_fwd,
                    start=locus.start,
                    end=locus.end,
                    percent_start=pct_start,
                    percent_length=pct_len,
                    feature_count=1,
                    features=[feat],
                )
            )
        sequences.append(
            GenomeSequence(
                source_id=group.chromosome,
                url=record_link(site_id, "genomic-sequence", group.chromosome),
                chromosome=group.chromosome,
                organism=group.organism or "",
                length=group.max_end,
                percent_length=seq_pct,
                feature_count=len(group.loci),
                regions=regions,
            )
        )
    return (max_len, sequences)


async def read_step_genome_view(
    session: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
    *,
    step: int | None = None,
) -> StepGenomeViewResponse:
    resolved = await resolve_step(
        ConversationRepository(session), conversation_id, user_id, step
    )
    report_name = GENOME_SUMMARY_REPORTS.get(resolved.record_class)
    if report_name is not None:
        try:
            raw_report = await get_strategy_api(resolved.site_id).run_step_report(
                resolved.wdk_step_id, report_name, {}
            )
        except WDKError as exc:
            if exc.status not in _FALLBACK_STATUSES:
                raise
        else:
            is_trunc, max_len, sequences, mapped = parse_wdk_genome_summary(
                raw_report, resolved.site_id, resolved.record_class
            )
            total = resolved.step.estimated_size or mapped
            if is_trunc:
                return StepGenomeViewResponse(
                    wdk_step_id=resolved.wdk_step_id,
                    step_name=resolved.step_name,
                    record_class=resolved.record_class or None,
                    site_id=resolved.site_id,
                    supported=True,
                    total_records=total,
                    sampled_records=0,
                    mapped_loci=0,
                    truncated=True,
                    display_limit_exceeded=True,
                    max_length=max_len,
                    wdk_url=resolved.wdk_url,
                    chromosomes=[],
                    sequences=[],
                )
            return StepGenomeViewResponse(
                wdk_step_id=resolved.wdk_step_id,
                step_name=resolved.step_name,
                record_class=resolved.record_class or None,
                site_id=resolved.site_id,
                supported=bool(sequences),
                unsupported_reason=(
                    None
                    if sequences
                    else "No genomic sequences returned for this step."
                ),
                total_records=total,
                sampled_records=mapped,
                mapped_loci=mapped,
                truncated=False,
                display_limit_exceeded=False,
                max_length=max_len,
                wdk_url=resolved.wdk_url,
                chromosomes=[],
                sequences=sequences,
            )

    offered = {field.name for field in resolved.fields}
    attrs = [name for name in _GENOMIC_CANDIDATES if name in offered]
    has_chrom = "chromosome" in attrs or "sequence_id" in attrs
    has_location = "gene_location_text" in attrs or "location_text" in attrs
    if not has_chrom and not has_location:
        return StepGenomeViewResponse(
            wdk_step_id=resolved.wdk_step_id,
            step_name=resolved.step_name,
            record_class=resolved.record_class or None,
            site_id=resolved.site_id,
            supported=False,
            unsupported_reason=(
                "This step's record type does not expose genomic coordinates."
            ),
            total_records=resolved.step.estimated_size or 0,
            sampled_records=0,
            mapped_loci=0,
            truncated=False,
            wdk_url=resolved.wdk_url,
            chromosomes=[],
            sequences=[],
        )

    record_id_col = resolved.record_type.record_id_attribute_name
    request_attrs = [record_id_col, *(name for name in attrs if name != record_id_col)]
    answer = await get_strategy_api(resolved.site_id).get_step_records(
        resolved.wdk_step_id,
        attributes=request_attrs,
        pagination={"offset": 0, "numRecords": GENOME_VIEW_CAP},
        view_filters=view_filters_for(resolved.record_class),
    )
    total = answer.meta.records_returned()
    loci = [
        locus
        for record in answer.records
        if (locus := _extract_locus(resolved.site_id, resolved.record_class, record))
        is not None
    ]
    chromosomes = group_loci_by_chromosome(loci)
    max_len, sequences = _chromosomes_to_sequences(resolved.site_id, chromosomes)
    return StepGenomeViewResponse(
        wdk_step_id=resolved.wdk_step_id,
        step_name=resolved.step_name,
        record_class=resolved.record_class or None,
        site_id=resolved.site_id,
        supported=bool(chromosomes),
        unsupported_reason=(
            None
            if chromosomes
            else "No records in this step included mappable chromosome coordinates."
        ),
        total_records=total,
        sampled_records=len(answer.records),
        mapped_loci=len(loci),
        truncated=total > len(answer.records),
        max_length=max_len,
        wdk_url=resolved.wdk_url,
        chromosomes=chromosomes,
        sequences=sequences,
    )


__all__ = [
    "GENOME_VIEW_CAP",
    "ChromosomeGroup",
    "GenomeLocus",
    "StepGenomeViewResponse",
    "group_loci_by_chromosome",
    "read_step_genome_view",
]
