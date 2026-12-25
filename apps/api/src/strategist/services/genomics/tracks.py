"""Survey JBrowse BigWig RNA-seq coverage tracks for an organism with build-keyed caching."""

from __future__ import annotations

import asyncio
import json
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue
from veupathdb.errors import VEuPathDBError
from veupathdb.jbrowse import (
    BigWigReader,
    JBrowseClient,
    JBrowseError,
    SubTrack,
    TrackConfig,
    get_jbrowse_client,
)
from veupathdb.wdk import WDKSearchConfig, get_strategy_api, get_wdk_client

from strategist.services.wdk_answer_cache import (
    read_cached_bytes,
    write_cached_bytes,
)

type TrackSortKey = Literal["mean_depth", "bases_covered", "max_value", "name"]

_ORG_SEARCH = "GenomeDataTypes"
_ORG_CACHE_SCHEMA = "org-abbrevs-v1"
_TRACK_CACHE_SCHEMA = "jbrowse-tracks-v1"
_TRACK_CONCURRENCY = 6
_COLD_SUBTRACK_CAP = 120
_ABBREV_ATTRS = ("organism_abbrev", "organismAbbrev", "abbrev", "name_for_filenames")


class _OrgEntry(CamelModel):
    model_config = ConfigDict(frozen=True)

    full_name: str
    abbrev: str


class TrackSurveyEntry(CamelModel):
    """Summary statistics from one BigWig subtrack header/zoom summary."""

    model_config = ConfigDict(frozen=True)

    track_label: str
    subtrack_name: str
    bases_covered: int | None = None
    mean_depth: float | None = None
    max_value: float | None = None
    min_value: float | None = None
    sum_data: float | None = None
    error: str | None = None


class TrackSurveyResult(CamelModel):
    """Filtered and ranked BigWig track survey for one organism."""

    model_config = ConfigDict(frozen=True)

    site_id: str
    organism: str
    organism_abbrev: str
    total_subtracks_indexed: int
    total_matching: int
    cold_cap_reached: bool = False
    cached: bool = False
    tracks: list[TrackSurveyEntry] = Field(default_factory=list)


async def _load_organism_entries(site_id: str) -> list[_OrgEntry]:
    cached_raw = await read_cached_bytes(
        site_id=site_id,
        kind="org_abbrevs",
        key_payload={"siteId": site_id},
        schema_version=_ORG_CACHE_SCHEMA,
    )
    if cached_raw is not None:
        raw_list: list[object] = json.loads(cached_raw)
        return [_OrgEntry.model_validate(item) for item in raw_list]

    api = get_strategy_api(site_id)
    declared = await api.get_record_type_info("organism")
    names = {field.name for field in declared.attributes}
    abbrev_attr = next((cand for cand in _ABBREV_ATTRS if cand in names), None)
    wanted: list[JsonValue] = [
        cand
        for cand in ("organism_full", abbrev_attr)
        if cand is not None and cand in names
    ]
    report_config: dict[str, JsonValue] = {
        "attributes": wanted,
        "pagination": {"offset": 0, "numRecords": -1},
    }
    answer = await get_wdk_client(site_id).run_search_report(
        "organism",
        _ORG_SEARCH,
        WDKSearchConfig(parameters={}),
        report_config,
    )
    entries: list[_OrgEntry] = []
    for record in answer.records:
        full_name = (
            record.attribute_text("organism_full")
            or (record.id[0].value if record.id else "")
        ).strip()
        abbrev = (
            (record.attribute_text(abbrev_attr) if abbrev_attr is not None else None)
            or (record.id[0].value if record.id else "")
        ).strip()
        if full_name and abbrev:
            entries.append(_OrgEntry(full_name=full_name, abbrev=abbrev))
    await write_cached_bytes(
        site_id=site_id,
        kind="org_abbrevs",
        key_payload={"siteId": site_id},
        data=json.dumps(
            [e.model_dump(by_alias=True, mode="json") for e in entries],
            separators=(",", ":"),
        ).encode("utf-8"),
        schema_version=_ORG_CACHE_SCHEMA,
    )
    return entries


async def resolve_organism_abbrev(site_id: str, organism: str) -> tuple[str, str]:
    """Resolve an organism name or abbreviation to ``(full_name, organism_abbrev)``."""
    needle = organism.strip()
    if not needle:
        msg = "organism must be non-empty."
        raise ValueError(msg)
    low = needle.casefold()
    entries = await _load_organism_entries(site_id)
    for entry in entries:
        if entry.abbrev.casefold() == low:
            return entry.full_name, entry.abbrev
    for entry in entries:
        if entry.full_name.casefold() == low:
            return entry.full_name, entry.abbrev
    matches = [
        entry
        for entry in entries
        if low in entry.full_name.casefold() or low in entry.abbrev.casefold()
    ]
    if len(matches) == 1:
        return matches[0].full_name, matches[0].abbrev
    if matches:
        sample = ", ".join(f"{e.full_name} ({e.abbrev})" for e in matches[:5])
        msg = f"Organism {needle!r} is ambiguous on {site_id}; matches: {sample}."
        raise ValueError(msg)
    available = ", ".join(f"{e.full_name} ({e.abbrev})" for e in entries[:5])
    msg = (
        f"Organism {needle!r} was not found on {site_id}. "
        f"Examples: {available or 'none listed'}."
    )
    raise ValueError(msg)


def _failed_survey_entry(
    track_label: str, subtrack_name: str, error_text: str
) -> TrackSurveyEntry:
    return TrackSurveyEntry(
        track_label=track_label,
        subtrack_name=subtrack_name,
        error=error_text,
    )


async def _summarize_one_subtrack(
    client: JBrowseClient,
    sem: asyncio.Semaphore,
    track: TrackConfig,
    sub: SubTrack,
) -> TrackSurveyEntry:
    label = track.key or track.label
    async with sem:
        try:
            summary = await BigWigReader(client, sub.data_path).summary()
        except (JBrowseError, VEuPathDBError, OSError) as exc:
            return _failed_survey_entry(label, sub.name, str(exc))
    if summary is None:
        return _failed_survey_entry(label, sub.name, "No BigWig summary header found.")
    return TrackSurveyEntry(
        track_label=label,
        subtrack_name=sub.name,
        bases_covered=summary.bases_covered,
        mean_depth=round(summary.mean_depth, 3),
        max_value=round(summary.max_value, 3),
        min_value=round(summary.min_value, 3),
        sum_data=round(summary.sum_data, 3),
    )


def _sort_entries(
    entries: list[TrackSurveyEntry], sort_by: TrackSortKey
) -> list[TrackSurveyEntry]:
    if sort_by == "name":
        return sorted(
            entries,
            key=lambda e: (e.track_label.casefold(), e.subtrack_name.casefold()),
        )
    if sort_by == "bases_covered":
        return sorted(entries, key=lambda e: e.bases_covered or -1, reverse=True)
    if sort_by == "max_value":
        return sorted(entries, key=lambda e: e.max_value or -1.0, reverse=True)
    return sorted(entries, key=lambda e: e.mean_depth or -1.0, reverse=True)


async def _load_track_summaries(
    site_id: str, abbrev: str
) -> tuple[list[TrackSurveyEntry], bool, bool]:
    key_payload: dict[str, object] = {"siteId": site_id, "abbrev": abbrev}
    cached_raw = await read_cached_bytes(
        site_id=site_id,
        kind="jbrowse_tracks",
        key_payload=key_payload,
        schema_version=_TRACK_CACHE_SCHEMA,
    )
    if cached_raw is not None:
        envelope: dict[str, object] = json.loads(cached_raw)
        raw_items = envelope.get("tracks", [])
        if isinstance(raw_items, list):
            return (
                [TrackSurveyEntry.model_validate(item) for item in raw_items],
                bool(envelope.get("coldCapReached", False)),
                True,
            )

    client = get_jbrowse_client(site_id)
    cov_tracks = await client.coverage_tracks(abbrev)
    pairs = [(track, sub) for track in cov_tracks for sub in track.subtracks()]
    cold_cap_reached = len(pairs) > _COLD_SUBTRACK_CAP
    chosen = pairs[:_COLD_SUBTRACK_CAP]
    sem = asyncio.Semaphore(_TRACK_CONCURRENCY)
    summaries = list(
        await asyncio.gather(
            *(_summarize_one_subtrack(client, sem, track, sub) for track, sub in chosen)
        )
    )
    await write_cached_bytes(
        site_id=site_id,
        kind="jbrowse_tracks",
        key_payload=key_payload,
        data=json.dumps(
            {
                "coldCapReached": cold_cap_reached,
                "tracks": [
                    entry.model_dump(by_alias=True, mode="json") for entry in summaries
                ],
            },
            separators=(",", ":"),
        ).encode("utf-8"),
        schema_version=_TRACK_CACHE_SCHEMA,
    )
    return summaries, cold_cap_reached, False


async def survey_organism_tracks(
    site_id: str,
    organism: str,
    *,
    query: str = "",
    sort_by: TrackSortKey = "mean_depth",
    limit: int = 30,
) -> TrackSurveyResult:
    """Summarize, filter, and rank JBrowse BigWig coverage tracks for an organism."""
    full_name, abbrev = await resolve_organism_abbrev(site_id, organism)
    all_entries, cold_cap_reached, cached = await _load_track_summaries(site_id, abbrev)
    needle = query.strip().casefold()
    matched = [
        entry
        for entry in all_entries
        if not needle
        or needle in f"{entry.track_label} {entry.subtrack_name}".casefold()
    ]
    ranked = _sort_entries(matched, sort_by)
    return TrackSurveyResult(
        site_id=site_id,
        organism=full_name,
        organism_abbrev=abbrev,
        total_subtracks_indexed=len(all_entries),
        total_matching=len(matched),
        cold_cap_reached=cold_cap_reached,
        cached=cached,
        tracks=ranked[:limit],
    )
