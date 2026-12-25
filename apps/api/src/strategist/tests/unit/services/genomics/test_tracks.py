"""Unit tests for organism abbreviation resolution and JBrowse track survey caching."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest
from veupathdb.jbrowse import BigWigSummary, SubTrack, TrackConfig
from veupathdb.wdk import WDKAnswer, WDKRecordType

from strategist.services.genomics import tracks


def _org_info() -> WDKRecordType:
    return WDKRecordType.model_validate(
        {
            "name": "organism",
            "urlSegment": "organism",
            "displayName": "Organism",
            "primaryKeyColumnRefs": ["organism"],
            "attributes": [
                {
                    "name": "organism_full",
                    "displayName": "Organism",
                    "columnDataType": "STRING",
                },
                {
                    "name": "organism_abbrev",
                    "displayName": "Abbrev",
                    "columnDataType": "STRING",
                },
            ],
        }
    )


def _org_answer() -> WDKAnswer:
    return WDKAnswer.model_validate(
        {
            "meta": {"totalCount": 2, "responseCount": 2},
            "records": [
                {
                    "displayName": "Homo sapiens",
                    "id": [{"name": "organism", "value": "Homo sapiens"}],
                    "attributes": {
                        "organism_full": "Homo sapiens",
                        "organism_abbrev": "hsapREF",
                    },
                },
                {
                    "displayName": "Mus musculus",
                    "id": [{"name": "organism", "value": "Mus musculus"}],
                    "attributes": {
                        "organism_full": "Mus musculus",
                        "organism_abbrev": "mmusC57",
                    },
                },
            ],
        }
    )


async def test_resolve_organism_abbrev_matches_abbrev_full_substring_and_caches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache: dict[str, bytes] = {}

    async def _read(
        *,
        site_id: str,
        kind: str,
        key_payload: dict[str, object],
        schema_version: str = "v1",
    ) -> bytes | None:
        return cache.get(f"{site_id}:{schema_version}:{kind}:{key_payload}")

    async def _write(
        *,
        site_id: str,
        kind: str,
        key_payload: dict[str, object],
        data: bytes,
        schema_version: str = "v1",
    ) -> bool:
        cache[f"{site_id}:{schema_version}:{kind}:{key_payload}"] = data
        return True

    api = Mock()
    api.get_record_type_info = AsyncMock(return_value=_org_info())
    client = Mock()
    client.run_search_report = AsyncMock(return_value=_org_answer())
    monkeypatch.setattr(tracks, "read_cached_bytes", _read)
    monkeypatch.setattr(tracks, "write_cached_bytes", _write)
    monkeypatch.setattr(tracks, "get_strategy_api", lambda _s: api)
    monkeypatch.setattr(tracks, "get_wdk_client", lambda _s: client)

    assert await tracks.resolve_organism_abbrev("hostdb", "hsapREF") == (
        "Homo sapiens",
        "hsapREF",
    )
    assert await tracks.resolve_organism_abbrev("hostdb", "mus musculus") == (
        "Mus musculus",
        "mmusC57",
    )
    assert await tracks.resolve_organism_abbrev("hostdb", "sapiens") == (
        "Homo sapiens",
        "hsapREF",
    )
    assert client.run_search_report.await_count == 1
    with pytest.raises(ValueError, match="not found"):
        await tracks.resolve_organism_abbrev("hostdb", "Drosophila")


async def test_survey_organism_tracks_ranks_filters_and_caches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache: dict[str, bytes] = {}
    summary_calls = 0

    async def _read(
        *,
        site_id: str,
        kind: str,
        key_payload: dict[str, object],
        schema_version: str = "v1",
    ) -> bytes | None:
        return cache.get(f"{site_id}:{schema_version}:{kind}:{key_payload}")

    async def _write(
        *,
        site_id: str,
        kind: str,
        key_payload: dict[str, object],
        data: bytes,
        schema_version: str = "v1",
    ) -> bool:
        cache[f"{site_id}:{schema_version}:{kind}:{key_payload}"] = data
        return True

    monkeypatch.setattr(tracks, "read_cached_bytes", _read)
    monkeypatch.setattr(tracks, "write_cached_bytes", _write)
    monkeypatch.setattr(
        tracks,
        "resolve_organism_abbrev",
        AsyncMock(return_value=("Homo sapiens", "hsapREF")),
    )
    jb_client = Mock()
    jb_client.coverage_tracks = AsyncMock(
        return_value=[
            TrackConfig(
                label="RNAseq",
                key="rnaseq",
                store_class="BigWig",
                url_templates=[
                    SubTrack(url="/store?data=low.bw", name="Low sample"),
                    SubTrack(url="/store?data=high.bw", name="High RNAseq"),
                ],
            )
        ]
    )
    monkeypatch.setattr(tracks, "get_jbrowse_client", lambda _s: jb_client)

    class _FakeBigWig:
        def __init__(self, _client: object, data_path: str) -> None:
            self._path = data_path

        async def summary(self) -> BigWigSummary:
            nonlocal summary_calls
            summary_calls += 1
            if self._path == "high.bw":
                return BigWigSummary(
                    bases_covered=100,
                    min_value=0.0,
                    max_value=500.0,
                    sum_data=20_000.0,
                    sum_squares=1.0,
                )
            return BigWigSummary(
                bases_covered=200,
                min_value=0.0,
                max_value=50.0,
                sum_data=2_000.0,
                sum_squares=1.0,
            )

    monkeypatch.setattr(tracks, "BigWigReader", _FakeBigWig)

    first = await tracks.survey_organism_tracks("hostdb", "Homo sapiens")
    assert first.cached is False
    assert [t.subtrack_name for t in first.tracks] == ["High RNAseq", "Low sample"]
    assert first.tracks[0].mean_depth == 200.0

    filtered = await tracks.survey_organism_tracks(
        "hostdb", "Homo sapiens", query="low", sort_by="bases_covered"
    )
    assert filtered.cached is True
    assert summary_calls == 2
    assert [t.subtrack_name for t in filtered.tracks] == ["Low sample"]
