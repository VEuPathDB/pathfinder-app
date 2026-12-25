"""Unit tests for the build-keyed WDK answer cache and parallel draft probing."""

from __future__ import annotations

import asyncio
import gzip
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from veupathdb.domain.parameters import InputDatasetValue, MultiPickValue, StringValue
from veupathdb.errors import WDKError
from veupathdb.wdk import (
    StrategyAPI,
    VEuPathDBClient,
    WDKAnswer,
    WDKColumnDistribution,
    WDKRecordType,
)

from strategist.persistence.repositories.wdk_answer_cache import (
    MAX_CACHED_PAYLOAD_BYTES,
)
from strategist.services import wdk_answer_cache
from strategist.services.experiment import draft_probe
from strategist.services.experiment.variant_comparison import VariantSpec


class _Box(BaseModel):
    value: str
    ids: frozenset[tuple[str, ...]] = frozenset()


class _FakeStore:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str, str], bytes] = {}
        self.pruned_for: list[tuple[str, str]] = []
        self.fail_reads = False
        self.fail_writes = False

    def factory(self) -> Any:
        @asynccontextmanager
        async def _session() -> AsyncIterator[object]:
            yield self

        return _session()

    async def commit(self) -> None:
        return None


@pytest.fixture(autouse=True)
def _reset_cache() -> Any:
    wdk_answer_cache.clear_wdk_answer_cache()
    wdk_answer_cache.use_wdk_cache_session_factory(None)
    yield
    wdk_answer_cache.clear_wdk_answer_cache()
    wdk_answer_cache.use_wdk_cache_session_factory(None)


def _patch_store(monkeypatch: pytest.MonkeyPatch, store: _FakeStore) -> None:
    async def _get(
        _session: object,
        *,
        site_id: str,
        build_number: str,
        cache_key: str,
    ) -> bytes | None:
        if store.fail_reads:
            stmt = "SELECT"
            raise OperationalError(stmt, {}, OSError("db down"))
        return store.rows.get((site_id, build_number, cache_key))

    async def _put(
        _session: object,
        *,
        site_id: str,
        build_number: str,
        cache_key: str,
        kind: str,
        payload_gz: bytes,
    ) -> bool:
        del kind
        if store.fail_writes:
            stmt = "INSERT"
            raise OperationalError(stmt, {}, OSError("db down"))
        if len(payload_gz) > MAX_CACHED_PAYLOAD_BYTES:
            return False
        store.rows[(site_id, build_number, cache_key)] = payload_gz
        return True

    async def _prune(
        _session: object,
        *,
        site_id: str,
        current_build: str,
        max_entries_per_site: int = 2_000,
    ) -> int:
        del max_entries_per_site
        store.pruned_for.append((site_id, current_build))
        stale = [k for k in store.rows if k[0] == site_id and k[1] != current_build]
        for key in stale:
            store.rows.pop(key, None)
        return len(stale)

    monkeypatch.setattr(wdk_answer_cache, "get_cached_wdk_answer", _get)
    monkeypatch.setattr(wdk_answer_cache, "put_cached_wdk_answer", _put)
    monkeypatch.setattr(wdk_answer_cache, "prune_wdk_answer_cache", _prune)
    wdk_answer_cache.use_wdk_cache_session_factory(store.factory)


def test_is_cacheable_search_rejects_user_and_dataset_inputs() -> None:
    assert wdk_answer_cache.is_cacheable_search(
        "GenesWithSignalPeptide", {"organism": MultiPickValue(values=["P. falciparum"])}
    )
    assert not wdk_answer_cache.is_cacheable_search("GeneByLocusTag", {})
    assert not wdk_answer_cache.is_cacheable_search("GroupsByNameList", {})
    assert not wdk_answer_cache.is_cacheable_search("GenesByEdaVizWithCompute", {})
    assert not wdk_answer_cache.is_cacheable_search(
        "GenesByText", {"ds_gene_ids": StringValue(value="123")}
    )
    assert not wdk_answer_cache.is_cacheable_search(
        "GenesByText", {"custom_dataset_id": StringValue(value="123")}
    )
    assert not wdk_answer_cache.is_cacheable_search(
        "GenesByText", {"ids": InputDatasetValue(dataset_id="99")}
    )


async def test_read_or_compute_hits_cache_and_invalidates_on_build_bump(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _FakeStore()
    _patch_store(monkeypatch, store)
    build = {"v": "71"}

    async def _build(_site: str) -> str:
        return build["v"]

    monkeypatch.setattr(wdk_answer_cache, "site_build", _build)
    calls = 0

    async def _compute() -> _Box:
        nonlocal calls
        calls += 1
        return _Box(value=f"b{build['v']}-{calls}", ids=frozenset({("g1", "t1")}))

    first = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "signalp"},
        model_type=_Box,
        compute=_compute,
    )
    second = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "signalp"},
        model_type=_Box,
        compute=_compute,
    )
    assert first == second == _Box(value="b71-1", ids=frozenset({("g1", "t1")}))
    assert calls == 1
    assert store.pruned_for == [("plasmodb", "71")]

    # Simulate a new build after TTL expires; old rows prune cleanly.
    build["v"] = "72"
    wdk_answer_cache._build_cache.clear()
    third = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "signalp"},
        model_type=_Box,
        compute=_compute,
    )
    assert third.value == "b72-2"
    assert calls == 2
    assert all(k[1] == "72" for k in store.rows)


async def test_oversized_payload_skips_storage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _FakeStore()
    _patch_store(monkeypatch, store)
    monkeypatch.setattr(wdk_answer_cache, "site_build", AsyncMock(return_value="71"))
    monkeypatch.setattr(wdk_answer_cache, "MAX_CACHED_PAYLOAD_BYTES", 8)

    stored = await wdk_answer_cache.write_cached_bytes(
        site_id="plasmodb",
        kind="table",
        key_payload={"k": "big"},
        data=b"x" * 2048,
    )
    assert stored is False
    assert store.rows == {}


async def test_cache_failures_degrade_to_live_compute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _FakeStore()
    store.fail_reads = True
    store.fail_writes = True
    _patch_store(monkeypatch, store)
    monkeypatch.setattr(
        wdk_answer_cache,
        "site_build",
        AsyncMock(side_effect=WDKError("down", status=503)),
    )

    out = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "fallback"},
        model_type=_Box,
        compute=lambda: asyncio.sleep(0, result=_Box(value="live")),
    )
    assert out == _Box(value="live")

    monkeypatch.setattr(wdk_answer_cache, "site_build", AsyncMock(return_value="71"))
    out2 = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "fallback2"},
        model_type=_Box,
        compute=lambda: asyncio.sleep(0, result=_Box(value="live-db-down")),
    )
    assert out2 == _Box(value="live-db-down")


async def test_corrupt_cached_bytes_recompute_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _FakeStore()
    _patch_store(monkeypatch, store)
    monkeypatch.setattr(wdk_answer_cache, "site_build", AsyncMock(return_value="71"))
    key = wdk_answer_cache.cache_key_for("v1", "probe", {"q": "corrupt"})
    store.rows[("plasmodb", "71", key)] = b"not-gzip"

    out = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "corrupt"},
        model_type=_Box,
        compute=lambda: asyncio.sleep(0, result=_Box(value="fresh")),
    )
    assert out == _Box(value="fresh")

    wdk_answer_cache.clear_wdk_answer_cache()
    store.rows[("plasmodb", "71", key)] = gzip.compress(b'{"wrong": 1}')
    out2 = await wdk_answer_cache.read_or_compute_cached(
        site_id="plasmodb",
        kind="probe",
        key_payload={"q": "corrupt"},
        model_type=_Box,
        compute=lambda: asyncio.sleep(0, result=_Box(value="schema-fresh")),
    )
    assert out2 == _Box(value="schema-fresh")


async def test_probe_search_answer_runs_full_and_organism_reports_concurrently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record_type = WDKRecordType.model_validate(
        {
            "urlSegment": "transcript",
            "fullName": "transcript.transcript",
            "displayName": "transcript",
            "displayNamePlural": "transcripts",
            "shortDisplayName": "transcript",
            "description": "",
            "recordIdAttributeName": "primary_key",
            "primaryKeyColumnRefs": ["source_id", "project_id"],
            "attributes": [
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
            ],
        }
    )
    api = Mock(spec=StrategyAPI)
    api.get_record_type_info = AsyncMock(return_value=record_type)

    both_entered = asyncio.Event()
    entered: set[str] = set()

    async def _report(*_args: object, **_kwargs: object) -> WDKAnswer:
        return WDKAnswer.model_validate(
            {
                "meta": {"totalCount": 1, "responseCount": 1},
                "records": [
                    {
                        "id": [{"name": "gene_source_id", "value": "PF3D7_0100100"}],
                        "displayName": "PF3D7_0100100",
                        "recordClassName": "TranscriptRecordClasses.TranscriptRecordClass",
                        "attributes": {
                            "gene_product": "kinase",
                            "organism_full": "Plasmodium falciparum 3D7",
                        },
                    }
                ],
            }
        )

    async def _full(*_args: object, **_kwargs: object) -> WDKAnswer:
        entered.add("full")
        if entered == {"full", "org"}:
            both_entered.set()
        await asyncio.wait_for(both_entered.wait(), timeout=2.0)
        return await _report()

    async def _org(*_args: object, **_kwargs: object) -> WDKColumnDistribution:
        entered.add("org")
        if entered == {"full", "org"}:
            both_entered.set()
        await asyncio.wait_for(both_entered.wait(), timeout=2.0)
        return WDKColumnDistribution.model_validate(
            {
                "statistics": {
                    "subsetSize": 1,
                    "numVarValues": 1,
                    "numDistinctValues": 1,
                    "numDistinctEntityRecords": 1,
                    "numMissingCases": 0,
                },
                "histogram": [
                    {
                        "value": 1,
                        "binStart": "Plasmodium falciparum 3D7",
                        "binEnd": "Plasmodium falciparum 3D7",
                        "binLabel": "Plasmodium falciparum 3D7",
                    }
                ],
            }
        )

    client = Mock(spec=VEuPathDBClient)
    client.run_search_report = AsyncMock(side_effect=_report)
    client.run_search_column_report = AsyncMock(side_effect=_org)
    monkeypatch.setattr(draft_probe, "get_strategy_api", lambda _s: api)
    monkeypatch.setattr(draft_probe, "get_wdk_client", lambda _s: client)
    monkeypatch.setattr(draft_probe, "run_variant_search", _full)
    monkeypatch.setattr(draft_probe, "count_search_answer", AsyncMock(return_value=100))

    store = _FakeStore()
    _patch_store(monkeypatch, store)
    monkeypatch.setattr(wdk_answer_cache, "site_build", AsyncMock(return_value="71"))

    spec = VariantSpec(
        label="Kinase",
        search_name="GenesByText",
        record_type="transcript",
        parameters={"text_expression": StringValue(value="kinase")},
    )
    first = await draft_probe.probe_search_answer("plasmodb", spec)
    second = await draft_probe.probe_search_answer("plasmodb", spec)

    assert entered == {"full", "org"}
    assert first == second
    assert first.gene_ids == frozenset({"PF3D7_0100100"})
    assert first.genome_percent == 1.0
    assert client.run_search_report.await_count == 1
