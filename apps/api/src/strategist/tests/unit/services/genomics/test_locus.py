"""Unit tests for gene model parsing, BigWig coverage/IR, and Tabix junction counts."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest
from veupathdb.jbrowse import GenomeWindow, JBrowseError, SubTrack, TrackConfig
from veupathdb.wdk import WDKRecordInstance

from strategist.services.gene_records.read import GeneRecordType
from strategist.services.genomics import locus
from strategist.services.genomics.models import (
    ExonSpan,
    GeneStructureSummary,
    IntronSpan,
)


def _gene_record() -> WDKRecordInstance:
    return WDKRecordInstance.model_validate(
        {
            "displayName": "TGME49_000100",
            "id": [
                {"name": "source_id", "value": "TGME49_000100"},
                {"name": "project_id", "value": "ToxoDB"},
            ],
            "attributes": {
                "organismAbbrev": "tgonME49",
                "organism": "Toxoplasma gondii ME49",
                "product": "hypothetical protein",
                "chromosome": "chrI",
            },
            "tables": {
                "GeneModelDump": [
                    {
                        "type": "Exon",
                        "transcript_ids": "tx1",
                        "sequence_id": "chrI",
                        "strand": "+",
                        "gm_start": "101",
                        "gm_end": "105",
                    },
                    {
                        "type": "Intron",
                        "transcript_ids": "tx1",
                        "sequence_id": "chrI",
                        "strand": "+",
                        "gm_start": "106",
                        "gm_end": "108",
                    },
                    {
                        "type": "Exon",
                        "transcript_ids": "tx1",
                        "sequence_id": "chrI",
                        "strand": "+",
                        "gm_start": "109",
                        "gm_end": "113",
                    },
                    {
                        "type": "Exon",
                        "transcript_ids": "tx_short",
                        "sequence_id": "chrI",
                        "strand": "+",
                        "gm_start": "101",
                        "gm_end": "104",
                    },
                ]
            },
        }
    )


async def test_read_gene_structure_picks_longest_transcript_and_derives_spans(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = Mock()
    api.get_single_record = AsyncMock(return_value=_gene_record())
    monkeypatch.setattr(locus, "get_strategy_api", lambda _s: api)
    monkeypatch.setattr(
        locus,
        "gene_record_type",
        AsyncMock(
            return_value=GeneRecordType(
                attribute_names=frozenset(
                    {"organismAbbrev", "organism", "product", "chromosome"}
                ),
                primary_key_refs=("source_id", "project_id"),
            )
        ),
    )

    summary = await locus.read_gene_structure("toxodb", "TGME49_000100")
    assert summary.transcript_id == "tx1"
    assert summary.organism_abbrev == "tgonME49"
    assert summary.start == 101
    assert summary.end == 113
    assert [(e.start, e.end, e.length) for e in summary.exons] == [
        (101, 105, 5),
        (109, 113, 5),
    ]
    assert [(i.start, i.end, i.length) for i in summary.introns] == [(106, 108, 3)]
    assert summary.available_transcripts == ["tx1", "tx_short"]

    selected = await locus.read_gene_structure(
        "toxodb", "TGME49_000100", transcript_id="tx_short"
    )
    assert selected.transcript_id == "tx_short"
    assert selected.introns == []


def test_parse_gene_model_derives_introns_when_missing() -> None:
    rows = [
        {
            "type": "Exon",
            "transcript_ids": "t1",
            "sequence_id": "chr2",
            "strand": "-",
            "gm_start": "20",
            "gm_end": "29",
        },
        {
            "type": "Exon",
            "transcript_ids": "t1",
            "sequence_id": "chr2",
            "strand": "-",
            "gm_start": "1",
            "gm_end": "10",
        },
    ]
    chosen, seqid, strand, exons, introns, _ = locus._parse_gene_model_table(rows, None)
    assert (chosen, seqid, strand) == ("t1", "chr2", "-")
    assert [(e.start, e.end) for e in exons] == [(1, 10), (20, 29)]
    assert [(i.start, i.end, i.length) for i in introns] == [(11, 19, 9)]


async def test_read_locus_sequence_caps_at_50kb_and_reads_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValueError, match="50,000 bp"):
        await locus.read_locus_sequence("toxodb", "tgonME49", "chrI", 1, 50_001)

    reader = Mock()
    reader.window = AsyncMock(
        return_value=GenomeWindow(seqid="chrI", start=10, sequence="ATGC")
    )
    monkeypatch.setattr(locus, "get_jbrowse_client", lambda _s: Mock())
    monkeypatch.setattr(locus, "GenomeReader", lambda _c: reader)

    start, end, seq = await locus.read_locus_sequence(
        "toxodb", "tgonME49", "chrI", 10, 13
    )
    assert (start, end, seq) == (10, 13, "ATGC")


async def test_read_locus_tracks_computes_ir_junctions_and_typed_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    structure = GeneStructureSummary(
        site_id="toxodb",
        gene_id="G1",
        transcript_id="t1",
        organism_abbrev="tgonME49",
        seqid="chrI",
        start=101,
        end=113,
        exons=[
            ExonSpan(index=1, start=101, end=105, length=5),
            ExonSpan(index=2, start=109, end=113, length=5),
        ],
        introns=[IntronSpan(index=1, start=106, end=108, length=3)],
    )
    cov_ok = TrackConfig(
        label="RNAseq A",
        key="rnaseq_a",
        store_class="BigWig",
        url_templates=[
            SubTrack(url="/service/jbrowse/store?data=good.bw", name="Oocyst"),
            SubTrack(url="/service/jbrowse/store?data=bad.bw", name="Broken"),
        ],
    )
    junc_track = TrackConfig(
        label="RNAseq A junctions",
        key="rnaseq_a_junc",
        store_class="GFF3Tabix",
        url_template="/service/jbrowse/store?data=junc.gff.gz",
    )
    client = Mock()
    client.coverage_tracks = AsyncMock(return_value=[cov_ok])
    client.junction_tracks = AsyncMock(return_value=[junc_track])
    monkeypatch.setattr(locus, "get_jbrowse_client", lambda _s: client)

    class _FakeBigWig:
        def __init__(self, _client: object, data_path: str) -> None:
            self._path = data_path

        async def depth(self, _seqid: str, _start: int, _end: int) -> list[float]:
            if self._path == "bad.bw":
                method = "GET"
                url = "https://example.invalid/bad.bw"
                raise JBrowseError(method, url, 404)
            # 5 exon bases @ 20, 3 intron bases @ 5, 5 exon bases @ 20
            return [20.0] * 5 + [5.0] * 3 + [20.0] * 5

    class _FakeTabix:
        def __init__(self, _client: object) -> None:
            pass

        async def lines(
            self, _track: TrackConfig, _seqid: str, _start: int, _end: int
        ) -> list[str]:
            return [
                "chrI\tjunc\tmatch\t106\t108\t42\t+\t.\tID=j1",
                "chrI\tjunc\tmatch\t100\t120\t3\t+\t.\tID=j2",
                "# comment",
            ]

    monkeypatch.setattr(locus, "BigWigReader", _FakeBigWig)
    monkeypatch.setattr(locus, "TabixReader", _FakeTabix)

    cov_rows, junc_rows, matched, truncated = await locus.read_locus_tracks(
        "toxodb", "tgonME49", structure, max_tracks=5
    )
    assert matched == 2
    assert truncated is False
    good, bad = cov_rows
    assert good.subtrack_name == "Oocyst"
    assert good.exon_median_depth == 20.0
    assert good.intron_median_depth == 5.0
    assert good.ir_ratio == 0.25
    assert good.error is None
    assert bad.subtrack_name == "Broken"
    assert bad.error is not None
    assert "404" in bad.error
    assert bad.ir_ratio is None

    (jrow,) = junc_rows
    assert jrow.total_junctions_in_locus == 2
    assert jrow.total_junction_reads == 45.0
    assert jrow.matched_intron_reads == {"intron_1": 42.0}
