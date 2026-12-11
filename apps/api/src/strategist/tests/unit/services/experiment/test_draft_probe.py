"""Unit tests for the AnswerService draft probe and sample-details reader."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from veupathdb.domain.parameters import MultiPickValue, StringValue
from veupathdb.wdk import (
    StrategyAPI,
    VEuPathDBClient,
    WDKAnswer,
    WDKColumnDistribution,
    WDKDatasetConfigIdList,
    WDKRecordType,
    WDKSearchConfig,
)

from strategist.services.evidence.comparisons import (
    run_fetch_sample_details,
    run_probe_search,
)
from strategist.services.experiment import draft_probe
from strategist.services.experiment.variant_comparison import READ_CAP, VariantSpec

_SITE = "plasmodb"


def _record_type(
    record_type: str = "transcript",
    *,
    attrs: list[dict[str, Any]] | None = None,
) -> WDKRecordType:
    default_attrs = [
        {
            "name": "gene_product",
            "displayName": "Product",
            "columnDataType": "STRING",
            "tools": {"reports": []},
        },
        {
            "name": "gene_name",
            "displayName": "Gene Name",
            "columnDataType": "STRING",
            "tools": {"reports": []},
        },
        {
            "name": "organism_full",
            "displayName": "Organism",
            "columnDataType": "STRING",
            "tools": {"reports": ["byValue"]},
        },
        {
            "name": "signalp_scores",
            "displayName": "SignalP",
            "columnDataType": "STRING",
            "tools": {"reports": []},
        },
    ]
    return WDKRecordType.model_validate(
        {
            "urlSegment": record_type,
            "fullName": f"{record_type}.{record_type}",
            "displayName": record_type,
            "displayNamePlural": f"{record_type}s",
            "shortDisplayName": record_type,
            "description": "",
            "recordIdAttributeName": "primary_key",
            "primaryKeyColumnRefs": ["source_id", "project_id"],
            "attributes": attrs if attrs is not None else default_attrs,
        }
    )


def _answer(total_count: int, records: list[dict[str, Any]]) -> WDKAnswer:
    return WDKAnswer.model_validate(
        {
            "meta": {"totalCount": total_count, "responseCount": len(records)},
            "records": records,
        }
    )


def _record(
    gene_id: str,
    *,
    transcript_id: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pk = [{"name": "gene_source_id", "value": gene_id}]
    if transcript_id is not None:
        pk.append({"name": "source_id", "value": transcript_id})
    pk.append({"name": "project_id", "value": "PlasmoDB"})
    return {
        "id": pk,
        "displayName": gene_id,
        "recordClassName": "TranscriptRecordClasses.TranscriptRecordClass",
        "attributes": attributes or {},
    }


def _distribution(rows: list[tuple[str, int]]) -> WDKColumnDistribution:
    total = sum(count for _, count in rows)
    return WDKColumnDistribution.model_validate(
        {
            "statistics": {
                "subsetSize": total,
                "numVarValues": total,
                "numDistinctValues": len(rows),
                "numDistinctEntityRecords": total,
                "numMissingCases": 0,
            },
            "histogram": [
                {
                    "value": count,
                    "binStart": org,
                    "binEnd": org,
                    "binLabel": org,
                }
                for org, count in rows
            ],
        }
    )


class TestProbeSearchAnswer:
    @pytest.mark.asyncio
    async def test_probes_attributes_dedupes_samples_reads_organisms_and_genome_percent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = Mock(spec=StrategyAPI)
        api.get_record_type_info = AsyncMock(return_value=_record_type())

        sample_answer = _answer(
            total_count=4,
            records=[
                _record(
                    "PF3D7_0100100",
                    transcript_id="PF3D7_0100100.1",
                    attributes={
                        "gene_product": "<i>protein kinase</i> 1",
                        "gene_name": "PK1",
                        "organism_full": "<i>Plasmodium falciparum</i> 3D7",
                        "signalp_scores": "SP=0.99",
                    },
                ),
                # Second transcript of the same gene must deduplicate in sample_genes.
                _record(
                    "PF3D7_0100100",
                    transcript_id="PF3D7_0100100.2",
                    attributes={
                        "gene_product": "protein kinase 1",
                        "gene_name": "PK1",
                        "organism_full": "Plasmodium falciparum 3D7",
                        "signalp_scores": "SP=0.99",
                    },
                ),
                _record(
                    "PF3D7_0200200",
                    transcript_id="PF3D7_0200200.1",
                    attributes={
                        "gene_product": "rhoptry protein",
                        "gene_name": None,
                        "organism_full": "<i>Plasmodium falciparum</i> 3D7",
                        "signalp_scores": "SP=0.80",
                    },
                ),
            ],
        )
        full_answer = _answer(
            total_count=4,
            records=[
                _record("PF3D7_0100100", transcript_id="PF3D7_0100100.1"),
                _record("PF3D7_0100100", transcript_id="PF3D7_0100100.2"),
                _record("PF3D7_0200200", transcript_id="PF3D7_0200200.1"),
                _record("PF3D7_0300300", transcript_id="PF3D7_0300300.1"),
            ],
        )

        client = Mock(spec=VEuPathDBClient)
        client.run_search_report = AsyncMock(side_effect=[sample_answer, full_answer])
        client.run_search_column_report = AsyncMock(
            return_value=_distribution([("<i>Plasmodium falciparum</i> 3D7", 4)])
        )
        count_mock = AsyncMock(return_value=5000)

        monkeypatch.setattr(draft_probe, "get_strategy_api", lambda _s: api)
        monkeypatch.setattr(draft_probe, "get_wdk_client", lambda _s: client)
        monkeypatch.setattr(
            "strategist.services.experiment.variant_comparison.get_wdk_client",
            lambda _s: client,
        )
        monkeypatch.setattr(draft_probe, "count_search_answer", count_mock)

        spec = VariantSpec(
            label="Kinase",
            search_name="GenesByText",
            record_type="transcript",
            parameters={
                "organism": MultiPickValue(values=["Plasmodium falciparum 3D7"]),
                "text_expression": StringValue(value="kinase"),
            },
        )
        probed = await run_probe_search(
            _SITE,
            spec,
            sample_limit=2,
            extra_columns=["signalp_scores", "undeclared_col"],
        )

        assert probed.total_count == 4
        assert probed.read_to_cap is False
        assert len(probed.sample_genes) == 2
        assert probed.sample_genes[0].gene_id == "PF3D7_0100100"
        assert probed.sample_genes[0].product == "protein kinase 1"
        assert probed.sample_genes[0].gene_name == "PK1"
        assert probed.sample_genes[0].organism == "Plasmodium falciparum 3D7"
        assert probed.sample_genes[0].extra == {"signalp_scores": "SP=0.99"}
        assert probed.sample_genes[1].gene_id == "PF3D7_0200200"

        # First report asks only declared attributes, with view_filters=None.
        first_call = client.run_search_report.call_args_list[0]
        report_cfg = first_call.kwargs.get("report_config") or first_call.args[3]
        assert report_cfg["attributes"] == [
            "gene_product",
            "gene_name",
            "organism_full",
            "signalp_scores",
        ]
        assert report_cfg["pagination"] == {"offset": 0, "numRecords": 6}
        assert first_call.kwargs["view_filters"] is None

        # Second call fetches every transcript record key without view filters.
        assert len(probed.record_keys) == 4
        assert ("PF3D7_0100100", "PF3D7_0100100.1", "PlasmoDB") in probed.record_keys
        assert probed.gene_ids == frozenset(
            {"PF3D7_0100100", "PF3D7_0200200", "PF3D7_0300300"}
        )

        assert len(probed.organisms) == 1
        assert probed.organisms[0].organism == "Plasmodium falciparum 3D7"
        assert probed.organisms[0].count == 4
        assert probed.genome_percent == 0.08
        assert probed.flags == []
        count_mock.assert_awaited_once_with(
            _SITE,
            "transcript",
            "GenesByTaxon",
            {"organism": MultiPickValue(values=["Plasmodium falciparum 3D7"])},
        )

    @pytest.mark.asyncio
    async def test_above_read_cap_skips_full_id_read_and_flags_read_cap(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = Mock(spec=StrategyAPI)
        api.get_record_type_info = AsyncMock(
            return_value=_record_type(
                attrs=[
                    {
                        "name": "gene_product",
                        "displayName": "Product",
                        "columnDataType": "STRING",
                        "tools": {"reports": []},
                    },
                    {
                        "name": "organism_full",
                        "displayName": "Organism",
                        "columnDataType": "STRING",
                        "tools": {"reports": ["byValue"]},
                    },
                ]
            )
        )
        client = Mock(spec=VEuPathDBClient)
        client.run_search_report = AsyncMock(
            return_value=_answer(READ_CAP + 10, [_record("PF3D7_0100100")])
        )
        client.run_search_column_report = AsyncMock(
            return_value=_distribution([("Plasmodium falciparum 3D7", READ_CAP + 10)])
        )
        monkeypatch.setattr(draft_probe, "get_strategy_api", lambda _s: api)
        monkeypatch.setattr(draft_probe, "get_wdk_client", lambda _s: client)
        monkeypatch.setattr(
            draft_probe, "count_search_answer", AsyncMock(return_value=None)
        )

        spec = VariantSpec(
            label="All",
            search_name="GenesByTaxon",
            record_type="transcript",
            parameters={
                "organism": MultiPickValue(values=["Plasmodium falciparum 3D7"])
            },
        )
        probed = await draft_probe.probe_search_answer(_SITE, spec)

        assert probed.total_count == READ_CAP + 10
        assert probed.read_to_cap is True
        assert probed.record_keys == frozenset()
        assert probed.gene_ids == frozenset()
        assert probed.genome_percent is None
        assert client.run_search_report.await_count == 1
        assert [f.kind for f in probed.flags] == ["read_cap_exceeded"]

    @pytest.mark.asyncio
    async def test_zero_hits_skips_column_and_full_reads_and_flags_empty(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = Mock(spec=StrategyAPI)
        api.get_record_type_info = AsyncMock(return_value=_record_type())
        client = Mock(spec=VEuPathDBClient)
        client.run_search_report = AsyncMock(return_value=_answer(0, []))
        client.run_search_column_report = AsyncMock()
        monkeypatch.setattr(draft_probe, "get_strategy_api", lambda _s: api)
        monkeypatch.setattr(draft_probe, "get_wdk_client", lambda _s: client)

        spec = VariantSpec(
            label="None",
            search_name="GenesByText",
            record_type="transcript",
            parameters={"text_expression": StringValue(value="nonexistent")},
        )
        probed = await draft_probe.probe_search_answer(_SITE, spec)

        assert probed.total_count == 0
        assert probed.read_to_cap is False
        assert probed.record_keys == frozenset()
        assert probed.organisms == []
        client.run_search_column_report.assert_not_awaited()
        assert [(f.kind, f.severity) for f in probed.flags] == [
            ("empty_result", "error")
        ]


class TestFetchSampleDetails:
    @pytest.mark.asyncio
    async def test_empty_ids_returns_empty_without_calling_wdk(self) -> None:
        assert await run_fetch_sample_details(_SITE, "transcript", []) == []

    @pytest.mark.asyncio
    async def test_queries_gene_by_locus_tag_for_up_to_12_unique_ids(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = Mock(spec=StrategyAPI)
        api.get_record_type_info = AsyncMock(return_value=_record_type())
        api.create_dataset = AsyncMock(return_value=777)

        client = Mock(spec=VEuPathDBClient)
        client.run_search_report = AsyncMock(
            return_value=_answer(
                2,
                [
                    _record(
                        "PF3D7_0200200",
                        transcript_id="PF3D7_0200200.1",
                        attributes={
                            "gene_product": "<i>actin</i>",
                            "gene_name": "ACT1",
                            "organism_full": "Plasmodium falciparum 3D7",
                        },
                    ),
                    _record(
                        "PF3D7_0100100",
                        transcript_id="PF3D7_0100100.1",
                        attributes={
                            "gene_product": "kinase",
                            "gene_name": "KIN1",
                            "organism_full": "Plasmodium falciparum 3D7",
                        },
                    ),
                ],
            )
        )
        monkeypatch.setattr(draft_probe, "get_strategy_api", lambda _s: api)
        monkeypatch.setattr(draft_probe, "get_wdk_client", lambda _s: client)

        asked = [f"PF3D7_{i:07d}" for i in range(1, 16)]
        samples = await run_fetch_sample_details(
            _SITE,
            "transcript",
            ["PF3D7_0200200", "PF3D7_0100100", "PF3D7_0200200", *asked],
        )

        dataset_arg = api.create_dataset.call_args.args[0]
        assert isinstance(dataset_arg, WDKDatasetConfigIdList)
        assert len(dataset_arg.source_content.ids) == 12

        report_call = client.run_search_report.call_args
        assert report_call.args[0] == "transcript"
        assert report_call.args[1] == "GeneByLocusTag"
        assert isinstance(report_call.args[2], WDKSearchConfig)
        assert report_call.args[2].parameters == {"ds_gene_ids": "777"}

        assert [s.gene_id for s in samples] == ["PF3D7_0200200", "PF3D7_0100100"]
        assert samples[0].product == "actin"
        assert samples[0].gene_name == "ACT1"
        assert samples[1].product == "kinase"
