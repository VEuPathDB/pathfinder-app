"""Unit tests for step results pagination, sorting, and genome view extraction."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from veupathdb.wdk import WDKRecordInstance

from strategist.services.conversations.step_genome import (
    GenomeLocus,
    _extract_locus,
    _normalize_strand,
    _parse_int,
    group_loci_by_chromosome,
)
from strategist.services.conversations.step_genome_summary import (
    parse_wdk_genome_summary,
)


def _record(record_id: str, attributes: dict[str, str | None]) -> WDKRecordInstance:
    return WDKRecordInstance.model_validate(
        {
            "displayName": record_id,
            "id": [{"name": "source_id", "value": record_id}],
            "attributes": attributes,
        }
    )


def test_parse_int_and_normalize_strand() -> None:
    assert _parse_int("12,345") == 12345
    assert _parse_int("  ") is None
    assert _parse_int("bad") is None
    assert _normalize_strand("forward") == "+"
    assert _normalize_strand("1") == "+"
    assert _normalize_strand("reverse") == "-"
    assert _normalize_strand("-1") == "-"
    assert _normalize_strand("+") == "+"
    assert _normalize_strand("-") == "-"
    assert _normalize_strand("unknown") is None


def test_extract_locus_prefers_explicit_coordinates() -> None:
    rec = _record(
        "PF3D7_0100100",
        {
            "chromosome": "Pf3D7_01_v3",
            "start_min": "10,000",
            "end_max": "12,500",
            "strand": "reverse",
            "organism": "Plasmodium falciparum 3D7",
            "gene_name": "VAR",
            "gene_product": "erythrocyte membrane protein 1",
        },
    )
    locus = _extract_locus("plasmodb", "transcript", rec)
    assert locus is not None
    assert locus.id == "PF3D7_0100100"
    assert locus.chromosome == "Pf3D7_01_v3"
    assert locus.start == 10000
    assert locus.end == 12500
    assert locus.strand == "-"
    assert locus.gene_name == "VAR"
    assert locus.url is not None
    assert locus.url.endswith("/app/record/gene/PF3D7_0100100")


def test_extract_locus_parses_location_text_fallback() -> None:
    rec = _record(
        "TGME49_217490",
        {
            "gene_location_text": "TGME49_chrVIII:1,234,567-1,240,000(+)",
            "product": "hypothetical protein",
        },
    )
    locus = _extract_locus("toxodb", "transcript", rec)
    assert locus is not None
    assert locus.chromosome == "TGME49_chrVIII"
    assert locus.start == 1234567
    assert locus.end == 1240000
    assert locus.strand == "+"
    assert locus.product == "hypothetical protein"


def test_extract_locus_returns_none_without_coordinates() -> None:
    rec = _record("DS_12345", {"display_name": "Some Dataset"})
    locus = _extract_locus("plasmodb", "dataset", rec)
    assert locus is None
    assert group_loci_by_chromosome([]) == []


def test_group_loci_natural_chromosome_sort() -> None:
    loci = [
        GenomeLocus(
            id="G10",
            url=None,
            organism="P. falciparum",
            chromosome="chr10",
            start=500,
            end=900,
        ),
        GenomeLocus(
            id="G2b",
            url=None,
            organism="P. falciparum",
            chromosome="chr2",
            start=2000,
            end=3000,
        ),
        GenomeLocus(
            id="G2a",
            url=None,
            organism="P. falciparum",
            chromosome="chr2",
            start=100,
            end=400,
        ),
    ]
    groups = group_loci_by_chromosome(loci)
    assert [g.chromosome for g in groups] == ["chr2", "chr10"]
    assert [loc.id for loc in groups[0].loci] == ["G2a", "G2b"]
    assert groups[0].max_end == 3000


def test_parse_wdk_genome_summary_validates_sequences_and_strips_html() -> None:
    truncated, max_len, seqs, mapped = parse_wdk_genome_summary(
        {"isTruncate": True, "maxLength": 5000, "sequences": []},
        "toxodb",
        "transcript",
    )
    assert (truncated, max_len, seqs, mapped) == (True, 5000, [], 0)

    truncated, max_len, seqs, mapped = parse_wdk_genome_summary(
        {
            "isTruncate": False,
            "isDetail": True,
            "maxLength": 1000000,
            "sequences": [
                {
                    "sourceId": "TGME49_chrVIII",
                    "chromosome": "VIII",
                    "organism": "Toxoplasma gondii ME49",
                    "length": 1000000,
                    "percentLength": 100.0,
                    "regions": [
                        {
                            "isForward": True,
                            "percentStart": 10.0,
                            "percentLength": 0.5,
                            "features": [
                                {
                                    "sourceId": "TGME49_217490",
                                    "isForward": True,
                                    "start": 100000,
                                    "end": 105000,
                                    "percentStart": 10.0,
                                    "percentLength": 0.5,
                                    "description": "<b>LCCL</b> domain",
                                }
                            ],
                        }
                    ],
                }
            ],
        },
        "toxodb",
        "transcript",
    )
    assert not truncated
    assert max_len == 1000000
    assert mapped == 1
    assert len(seqs) == 1
    feat = seqs[0].regions[0].features[0]
    assert feat.description == "LCCL domain"
    assert feat.sequence_id == "TGME49_chrVIII"
    assert feat.url is not None
    assert "TGME49_217490" in feat.url

    with pytest.raises(ValidationError):
        parse_wdk_genome_summary(
            {"sequences": [{"regions": []}]}, "toxodb", "transcript"
        )
