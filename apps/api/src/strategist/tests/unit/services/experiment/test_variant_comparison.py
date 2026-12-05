"""run_variant_comparison runs each variant's search via the anonymous report
endpoint and compares result gene sets - sizes, pairwise Jaccard, and the
genes unique to each variant. No control sets, no scoring: exploratory only.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import JsonValue
from veupathdb.domain import WDKRecordIdPart
from veupathdb.domain.parameters import MultiPickValue, NumberValue, StringValue
from veupathdb.errors import WDKError
from veupathdb.wdk import (
    VEuPathDBClient,
    WDKAnswer,
    WDKAnswerMeta,
    WDKRecordInstance,
)

from strategist.services.experiment import variant_comparison
from strategist.services.experiment.variant_comparison import (
    PairwiseOverlap,
    UniqueGene,
    VariantComparison,
    VariantResult,
    VariantSpec,
    run_variant_comparison,
)


def _answer(gene_ids: list[str]) -> WDKAnswer:
    return WDKAnswer(
        records=[
            WDKRecordInstance(id=[WDKRecordIdPart(name="gene_source_id", value=gid)])
            for gid in gene_ids
        ],
        meta=WDKAnswerMeta(
            total_count=len(gene_ids),
            display_total_count=len(gene_ids),
            view_total_count=len(gene_ids),
            display_view_total_count=len(gene_ids),
        ),
    )


def _patch_client(
    monkeypatch: pytest.MonkeyPatch, results_by_search_value: dict[str, list[str]]
) -> None:
    async def _run_search_report(
        record_type: str,
        search_name: str,
        search_config: Any,
        report_config: Any,
        view_filters: Any,
    ) -> Any:
        # Key the mock on the fold_change param value so each variant differs.
        value = search_config.parameters.get("fold_change", "")
        return _answer(results_by_search_value[value])

    client = MagicMock()
    client.run_search_report = AsyncMock(side_effect=_run_search_report)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)


@pytest.mark.asyncio
async def test_compares_sizes_overlap_and_unique_genes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_client(
        monkeypatch,
        {
            "2": ["g1", "g2", "g3", "g4"],
            "5": ["g3", "g4", "g5"],
        },
    )
    specs = [
        VariantSpec(
            label="2-fold",
            search_name="GenesByRNASeq",
            record_type="transcript",
            parameters={"fold_change": NumberValue(value=2.0)},
        ),
        VariantSpec(
            label="5-fold",
            search_name="GenesByRNASeq",
            record_type="transcript",
            parameters={"fold_change": NumberValue(value=5.0)},
        ),
    ]
    result = await run_variant_comparison("plasmodb", specs)

    by_label = {v.label: v for v in result.variants}
    assert by_label["2-fold"].gene_count == 4
    assert by_label["5-fold"].gene_count == 3
    # g1,g2 are unique to 2-fold; g5 unique to 5-fold.
    assert by_label["2-fold"].unique_count == 2
    assert [g.gene_id for g in by_label["2-fold"].sample_unique_genes] == ["g1", "g2"]
    assert by_label["5-fold"].unique_count == 1
    assert [g.gene_id for g in by_label["5-fold"].sample_unique_genes] == ["g5"]

    assert len(result.overlaps) == 1
    ov = result.overlaps[0]
    assert ov.shared == 2  # g3, g4 shared
    assert ov.jaccard == round(2 / 5, 4)  # 2 shared of 5 total
    assert (ov.shared_at_least, result.read_cap) == (False, None)
    assert [v.unique_at_least for v in result.variants] == [False, False]


@pytest.mark.asyncio
async def test_one_failing_variant_does_not_crash_the_comparison(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A WDK error on ONE variant (e.g. a missing required param) must not
    blow up the whole comparison - the bad variant is reported with an
    error and the others still compare."""

    async def _run_search_report(
        record_type: str,
        search_name: str,
        search_config: Any,
        report_config: Any,
        view_filters: Any,
    ) -> Any:
        value = search_config.parameters.get("fold_change", "")
        if value == "bad":
            msg = "Parameter 'fold_change' is invalid"
            raise WDKError(msg)
        return _answer(["g1", "g2"])

    client = MagicMock()
    client.run_search_report = AsyncMock(side_effect=_run_search_report)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)

    specs = [
        VariantSpec(
            label="good",
            search_name="S",
            record_type="transcript",
            parameters={"fold_change": NumberValue(value=2.0)},
        ),
        VariantSpec(
            label="bad",
            search_name="S",
            record_type="transcript",
            parameters={"fold_change": NumberValue(value=0.0)},
        ),
    ]
    # Force the second variant's wire value to "bad" via monkeypatching wire_map.
    monkeypatch.setattr(
        variant_comparison,
        "wire_map",
        lambda params: {
            "fold_change": "bad" if params["fold_change"].value == 0.0 else "2"
        },
    )

    result = await run_variant_comparison("plasmodb", specs)
    by_label = {v.label: v for v in result.variants}
    assert by_label["good"].gene_count == 2
    assert by_label["good"].error is None
    assert by_label["bad"].error == (
        "VEuPathDB service error: Parameter 'fold_change' is invalid"
    )


# A transcript search near the row cap: each gene has two transcripts, so the
# genes fit under the cap and the transcripts do not.
_GENES = 26_000
_TRANSCRIPTS_PER_GENE = 2


def _transcript_row(gene: int, transcript: int) -> JsonValue:
    return {
        "id": [
            {"name": "gene_source_id", "value": f"PF3D7_{gene:06d}"},
            {"name": "source_id", "value": f"PF3D7_{gene:06d}.{transcript}"},
            {"name": "project_id", "value": "PlasmoDB"},
        ],
        "attributes": {},
    }


class _TranscriptSite:
    """Answers a transcript report the way WDK does, one row per transcript.

    The representative transcript view filter makes it one row per gene.
    """

    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []

    async def __call__(
        self, path: str, json: dict[str, Any] | None = None, **_: object
    ) -> JsonValue:
        body = json or {}
        self.bodies.append(body)
        per_gene = 1 if "viewFilters" in body else _TRANSCRIPTS_PER_GENE
        cap = body["reportConfig"]["pagination"]["numRecords"]
        rows = [
            _transcript_row(gene, n)
            for gene in range(_GENES)
            for n in range(1, per_gene + 1)
        ][:cap]
        return {
            "records": rows,
            "meta": {
                "totalCount": _GENES * _TRANSCRIPTS_PER_GENE,
                "displayTotalCount": _GENES,
                "viewTotalCount": _GENES * per_gene,
                "displayViewTotalCount": _GENES,
                "responseCount": len(rows),
                "recordClassName": "transcript",
            },
        }


def _reporting_as_sent() -> VEuPathDBClient:
    """A client whose report sends the values as given, reading no definition."""
    return VEuPathDBClient("https://example.invalid/service")


@pytest.mark.asyncio
async def test_a_transcript_search_reports_one_row_per_gene_under_the_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = _TranscriptSite()
    client = _reporting_as_sent()
    monkeypatch.setattr(client, "post", site)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)

    result = await run_variant_comparison(
        "plasmodb",
        [
            VariantSpec(
                label="near the cap",
                search_name="GenesByMolecularWeight",
                record_type="transcript",
                parameters={"min_molecular_weight": NumberValue(value=1.0)},
            )
        ],
    )

    assert site.bodies[0]["viewFilters"] == [
        {"name": "representativeTranscriptOnly", "value": {}, "disabled": False}
    ]
    assert result.read_cap is None
    assert result.variants[0].gene_count == _GENES


# Rows tritrypdb answers for GenesByText on T. congolense IL3000 product
# descriptions, keyed by the text term each variant sends.
_PRODUCT_ROWS: dict[str, list[tuple[str, str]]] = {
    "GPI anchored": [
        (
            "TcIL3000_0_29570",
            "Glucose-6-phosphate isomerase (GPI) (EC 5.3.1.9)",
        ),
        ("TcIL3000_10_11240", "gpi mannosyltransferase 2"),
        ("TcIL3000.11.1490", "GPI anchored cell wall protein"),
    ],
    '"GPI anchored"': [
        ("TcIL3000.11.1490", "GPI anchored cell wall protein"),
    ],
}


def _product_row(gene_id: str, product: str, asked: list[str]) -> JsonValue:
    return {
        "id": [
            {"name": "gene_source_id", "value": gene_id},
            {"name": "source_id", "value": f"{gene_id}:mRNA"},
            {"name": "project_id", "value": "TriTrypDB"},
        ],
        "attributes": dict.fromkeys(asked, product),
    }


class _ProductSite:
    """Answers a report with each requested attribute, the way WDK does."""

    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []

    async def __call__(
        self, path: str, json: dict[str, Any] | None = None, **_: object
    ) -> JsonValue:
        body = json or {}
        self.bodies.append(body)
        asked = body["reportConfig"]["attributes"]
        term = body["searchConfig"]["parameters"]["text_expression"]
        rows = [
            _product_row(gene_id, product, asked)
            for gene_id, product in _PRODUCT_ROWS[term]
        ]
        return {
            "records": rows,
            "meta": {
                "totalCount": len(rows),
                "displayTotalCount": len(rows),
                "viewTotalCount": len(rows),
                "displayViewTotalCount": len(rows),
                "responseCount": len(rows),
                "recordClassName": "transcript",
            },
        }


def _text_variants(record_type: str) -> list[VariantSpec]:
    return [
        VariantSpec(
            label=label,
            search_name="GenesByText",
            record_type=record_type,
            parameters={"text_expression": StringValue(value=term)},
        )
        for label, term in (("word", "GPI anchored"), ("phrase", '"GPI anchored"'))
    ]


@pytest.mark.parametrize(
    ("record_type", "attribute"), [("transcript", "gene_product"), ("gene", "product")]
)
@pytest.mark.asyncio
async def test_each_unique_gene_carries_the_product_its_record_names(
    monkeypatch: pytest.MonkeyPatch, record_type: str, attribute: str
) -> None:
    site = _ProductSite()
    client = _reporting_as_sent()
    monkeypatch.setattr(client, "post", site)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)

    result = await run_variant_comparison("tritrypdb", _text_variants(record_type))

    assert [body["reportConfig"]["attributes"] for body in site.bodies] == [
        [attribute],
        [attribute],
    ]
    assert result.variants[0].sample_unique_genes == [
        UniqueGene(
            gene_id="TcIL3000_0_29570",
            product="Glucose-6-phosphate isomerase (GPI) (EC 5.3.1.9)",
        ),
        UniqueGene(gene_id="TcIL3000_10_11240", product="gpi mannosyltransferase 2"),
    ]
    assert result.variants[1].sample_unique_genes == []


@pytest.mark.asyncio
async def test_a_record_type_that_names_no_product_samples_ids_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = _ProductSite()
    client = _reporting_as_sent()
    monkeypatch.setattr(client, "post", site)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)

    result = await run_variant_comparison("tritrypdb", _text_variants("pathway"))

    assert [body["reportConfig"]["attributes"] for body in site.bodies] == [[], []]
    assert result.variants[0].sample_unique_genes == [
        UniqueGene(gene_id="TcIL3000_0_29570"),
        UniqueGene(gene_id="TcIL3000_10_11240"),
    ]


@pytest.mark.asyncio
async def test_each_variant_states_the_values_it_differs_by(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _run_search_report(
        record_type: str,
        search_name: str,
        search_config: Any,
        report_config: Any,
        view_filters: Any,
    ) -> Any:
        return _answer(["g1", "g2"])

    client = MagicMock()
    client.run_search_report = AsyncMock(side_effect=_run_search_report)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)
    expression = StringValue(value='"polar tube protein"')
    specs = [
        VariantSpec(
            label=label,
            search_name="GenesByText",
            record_type="transcript",
            parameters={
                "text_expression": expression,
                "text_fields": MultiPickValue(values=fields),
            },
        )
        for label, fields in (
            ("Product field", ["product"]),
            ("Product and name", ["product", "name"]),
        )
    ]

    result = await run_variant_comparison("plasmodb", specs)

    differs = [
        {"text_fields": '["product"]'},
        {"text_fields": '["product", "name"]'},
    ]
    assert [v.differs_by for v in result.variants] == differs
    assert [v.differs_by for v in result.fact().variants] == differs


@pytest.mark.asyncio
async def test_a_variant_names_a_value_by_its_parameters_display_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _run_search_report(
        record_type: str,
        search_name: str,
        search_config: Any,
        report_config: Any,
        view_filters: Any,
    ) -> Any:
        return _answer(["g1", "g2"])

    client = MagicMock()
    client.run_search_report = AsyncMock(side_effect=_run_search_report)
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: client)
    specs = [
        VariantSpec(
            label=version,
            search_name="GenesWithSignalPeptide",
            record_type="transcript",
            parameters={"signalp_version": StringValue(value=version)},
            display_names={"signalp_version": "Version"},
        )
        for version in ("SignalP-5.0", "SignalP-6.0")
    ]

    result = await run_variant_comparison("plasmodb", specs)

    assert [v.model_dump(by_alias=True)["differsLines"] for v in result.variants] == [
        ["Version: SignalP-5.0"],
        ["Version: SignalP-6.0"],
    ]


def test_an_overlap_states_its_share_in_two_decimals() -> None:
    read = PairwiseOverlap(a="5", b="6", shared=474, jaccard=0.6395)
    partial = PairwiseOverlap(
        a="5", b="6", shared=1200, shared_at_least=True, jaccard=None
    )

    assert [o.model_dump(by_alias=True)["text"] for o in (read, partial)] == [
        "474 shared, Jaccard 0.64",
        "at least 1,200 shared",
    ]


def _variant(label: str, genes: int) -> VariantResult:
    return VariantResult(
        label=label,
        search_name="GenesWithSignalPeptide",
        gene_count=genes,
        unique_count=0,
        sample_unique_genes=[],
    )


def test_the_caption_counts_the_variants_and_the_largest_in_words() -> None:
    one = VariantComparison(variants=[_variant("5", 1)], overlaps=[])
    two = VariantComparison(
        variants=[_variant("5", 649), _variant("6", 479)], overlaps=[]
    )

    assert [c.model_dump(by_alias=True)["caption"] for c in (one, two)] == [
        "1 variant, 1 gene in the largest",
        "2 variants, 649 genes in the largest",
    ]
