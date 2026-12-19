"""Typed models and parsers for VEuPathDB native GenomeSummaryView WDK reports."""

from __future__ import annotations

from typing import Final

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import BaseModel, ConfigDict, Field
from veupathdb import strip_html_tags

from strategist.services.conversations.step_results import record_link

GENOME_SUMMARY_REPORTS: Final[dict[str, str]] = {
    "transcript": "geneGenomeSummaryView",
    "genomic-segment": "dynamicSpanSummaryView",
}


class _WdkFeature(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    source_id: str = Field(alias="sourceId")
    is_forward: bool = Field(alias="isForward", default=True)
    sequence_id: str = Field(alias="sequenceId", default="")
    start: int
    end: int
    percent_start: float = Field(alias="percentStart", default=0.0)
    percent_length: float = Field(alias="percentLength", default=0.0)
    context: str = ""
    description: str = ""


class _WdkRegion(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    is_forward: bool = Field(alias="isForward", default=True)
    percent_start: float = Field(alias="percentStart", default=0.0)
    percent_length: float = Field(alias="percentLength", default=0.0)
    features: list[_WdkFeature] = Field(default_factory=list)


class _WdkSequence(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    source_id: str = Field(alias="sourceId")
    length: int = 0
    percent_length: float = Field(alias="percentLength", default=0.0)
    chromosome: str = ""
    organism: str = ""
    organism_abbrev: str = Field(alias="organismAbbrev", default="")
    regions: list[_WdkRegion] = Field(default_factory=list)
    features: list[_WdkFeature] = Field(default_factory=list)


class _WdkGenomeSummaryReport(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    is_truncate: bool = Field(alias="isTruncate", default=False)
    is_detail: bool = Field(alias="isDetail", default=False)
    max_length: int = Field(alias="maxLength", default=0)
    sequences: list[_WdkSequence] = Field(default_factory=list)


class GenomeFeature(CamelModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    url: str | None = None
    is_forward: bool
    sequence_id: str
    start: int
    end: int
    percent_start: float
    percent_length: float
    context: str = ""
    description: str = ""


class GenomeRegion(CamelModel):
    model_config = ConfigDict(frozen=True)

    id: str
    is_forward: bool
    start: int
    end: int
    percent_start: float
    percent_length: float
    feature_count: int
    features: list[GenomeFeature]


class GenomeSequence(CamelModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    url: str | None = None
    chromosome: str
    organism: str
    length: int
    percent_length: float
    feature_count: int
    regions: list[GenomeRegion]


def parse_wdk_genome_summary(
    raw: object,
    site_id: str,
    record_class: str,
) -> tuple[bool, int, list[GenomeSequence], int]:
    """Validate a native WDK GenomeSummaryView report payload into typed models.

    Returns ``(is_truncated, max_length, sequences, mapped_features)``.
    """
    report = _WdkGenomeSummaryReport.model_validate(raw)
    if report.is_truncate:
        return (True, report.max_length, [], 0)
    sequences: list[GenomeSequence] = []
    mapped = 0
    for seq in report.sequences:
        regions: list[GenomeRegion] = []
        seq_features = 0
        for ridx, region in enumerate(seq.regions):
            feats = [
                GenomeFeature(
                    source_id=feat.source_id,
                    url=record_link(site_id, record_class, feat.source_id),
                    is_forward=feat.is_forward,
                    sequence_id=feat.sequence_id or seq.source_id,
                    start=feat.start,
                    end=feat.end,
                    percent_start=feat.percent_start,
                    percent_length=feat.percent_length,
                    context=strip_html_tags(feat.context).strip(),
                    description=strip_html_tags(feat.description).strip(),
                )
                for feat in region.features
            ]
            if not feats:
                continue
            seq_features += len(feats)
            start = min(f.start for f in feats)
            end = max(f.end for f in feats)
            regions.append(
                GenomeRegion(
                    id=f"{seq.source_id}:{ridx}:{start}-{end}",
                    is_forward=region.is_forward,
                    start=start,
                    end=end,
                    percent_start=region.percent_start,
                    percent_length=region.percent_length,
                    feature_count=len(feats),
                    features=feats,
                )
            )
        mapped += seq_features
        sequences.append(
            GenomeSequence(
                source_id=seq.source_id,
                url=record_link(site_id, "genomic-sequence", seq.source_id),
                chromosome=seq.chromosome or seq.source_id,
                organism=seq.organism,
                length=seq.length,
                percent_length=seq.percent_length,
                feature_count=seq_features,
                regions=regions,
            )
        )
    return (False, report.max_length, sequences, mapped)
