"""Anonymous AnswerService probe and sample-details reader for drafted searches."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping, Sequence

from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import JSONObject
from pydantic import ConfigDict
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringValue,
    wire_map,
)
from veupathdb.wdk import (
    WDKAnswer,
    WDKAttributeField,
    WDKDatasetConfigIdList,
    WDKDatasetIdListContent,
    WDKSearchConfig,
    get_strategy_api,
    get_wdk_client,
)
from veupathdb_mcp.catalog import (
    PHYLETIC_PROFILE_SEARCH,
    PhyleticSelectionSummary,
    describe_phyletic_selection,
    phyletic_tree_for_search,
)
from veupathdb_mcp.wdk import count_search_answer

from strategist.domain.strategy.draft import (
    DraftFlag,
    DraftSampleRecord,
    OrganismShare,
    leaf_sanity_flags,
)
from strategist.services.experiment._draft_probe_samples import (
    dedup_samples,
    select_attributes,
)
from strategist.services.experiment.tally_rows import distribution_rows
from strategist.services.experiment.variant_comparison import (
    READ_CAP,
    VariantSpec,
    run_variant_search,
)
from strategist.services.strategies.filter_summary import empty_filter_probe_note
from strategist.services.strategies.sheet_params import catalog_search_definition
from strategist.services.wdk_answer_cache import (
    is_cacheable_search,
    is_wdk_cache_configured,
    read_cached_bytes,
    read_or_compute_cached,
    write_cached_bytes,
)

_BY_VALUE = "byValue"
_DEFAULT_SAMPLE_LIMIT = 12
_ORGANISM_SEARCH = "GenesByTaxon"
_SAMPLE_OVERFETCH_FACTOR = 3
_PROBE_CACHE_SCHEMA = "probe-v1"
_ORGANISM_COUNT_SCHEMA = "org-count-v1"


class ProbedSearch(CamelModel):
    """Summary of probing one search against WDK without creating a step."""

    model_config = ConfigDict(frozen=True)

    total_count: int
    genome_percent: float | None
    read_to_cap: bool
    sample_genes: list[DraftSampleRecord]
    organisms: list[OrganismShare]
    record_keys: frozenset[tuple[str, ...]]
    gene_ids: frozenset[str]
    effective_params: dict[str, str]
    flags: list[DraftFlag]
    phyletic_resolution: PhyleticSelectionSummary | None = None


def _text_param(parameters: Mapping[str, ParamValue], key: str) -> str:
    match parameters.get(key):
        case StringValue(value=value):
            return value
        case MultiPickValue(values=values):
            return ",".join(values)
        case _:
            return ""


def _expects_single_organism(parameters: Mapping[str, ParamValue]) -> bool:
    for name, value in parameters.items():
        if "organism" not in name.lower():
            continue
        match value:
            case MultiPickValue(values=values) if len(values) == 1:
                return True
            case SinglePickValue(value=selected) if selected:
                return True
            case StringValue(value=selected) if selected and "," not in selected:
                return True
    return False


async def _organism_shares(
    site_id: str,
    spec: VariantSpec,
    wire_params: dict[str, str],
    org_field: WDKAttributeField | None,
) -> list[OrganismShare]:
    if org_field is None or _BY_VALUE not in org_field.tools.reports:
        return []
    distribution = await get_wdk_client(site_id).run_search_column_report(
        spec.record_type,
        spec.search_name,
        WDKSearchConfig(parameters=wire_params),
        org_field.name,
    )
    return [
        OrganismShare(organism=row.value, count=row.count)
        for row in distribution_rows(distribution)
        if row.count > 0
    ]


async def _cached_organism_genome_count(site_id: str, organism: str) -> int | None:
    if not is_wdk_cache_configured():
        return await count_search_answer(
            site_id,
            "transcript",
            _ORGANISM_SEARCH,
            {"organism": MultiPickValue(values=[organism])},
        )
    key_payload: JSONObject = {"organism": organism}
    cached = await read_cached_bytes(
        site_id=site_id,
        kind="organism_count",
        key_payload=key_payload,
        schema_version=_ORGANISM_COUNT_SCHEMA,
    )
    if cached is not None:
        text = cached.decode("utf-8").strip()
        if text.isdigit():
            return int(text)
    genome_total = await count_search_answer(
        site_id,
        "transcript",
        _ORGANISM_SEARCH,
        {"organism": MultiPickValue(values=[organism])},
    )
    if genome_total is not None and genome_total > 0:
        await write_cached_bytes(
            site_id=site_id,
            kind="organism_count",
            key_payload=key_payload,
            data=str(genome_total).encode("utf-8"),
            schema_version=_ORGANISM_COUNT_SCHEMA,
        )
    return genome_total


async def _genome_percent(
    site_id: str,
    record_type: str,
    total_count: int,
    organisms: Sequence[OrganismShare],
) -> float | None:
    if record_type != "transcript" or len(organisms) != 1:
        return None
    genome_total = await _cached_organism_genome_count(site_id, organisms[0].organism)
    if genome_total is None or genome_total <= 0:
        return None
    return round((total_count / genome_total) * 100.0, 2)


async def _fetch_full_keys(
    site_id: str,
    spec: VariantSpec,
    *,
    should_fetch: bool,
) -> WDKAnswer | None:
    if not should_fetch:
        return None
    return await run_variant_search(site_id, spec, attributes=(), every_transcript=True)


async def _resolve_phyletic_summary(
    site_id: str, spec: VariantSpec
) -> PhyleticSelectionSummary | None:
    if spec.search_name != PHYLETIC_PROFILE_SEARCH:
        return None
    definition = await catalog_search_definition(
        site_id, spec.record_type, spec.search_name
    )
    tree = await phyletic_tree_for_search(site_id, definition)
    if tree is None:
        return None
    return describe_phyletic_selection(
        tree,
        _text_param(spec.parameters, "included_species"),
        _text_param(spec.parameters, "excluded_species"),
    )


async def _probe_search_live(
    site_id: str,
    spec: VariantSpec,
    *,
    sample_limit: int,
    extra_columns: Sequence[str],
) -> ProbedSearch:
    info = await get_strategy_api(site_id).get_record_type_info(spec.record_type)
    declared = {field.name: field for field in info.attributes}
    attrs = select_attributes(spec.record_type, declared, extra_columns)
    wire_params = wire_map(spec.parameters)

    answer = await get_wdk_client(site_id).run_search_report(
        spec.record_type,
        spec.search_name,
        WDKSearchConfig(parameters=wire_params),
        report_config={
            "attributes": list(attrs.all_valid),
            "pagination": {
                "offset": 0,
                "numRecords": sample_limit * _SAMPLE_OVERFETCH_FACTOR,
            },
        },
        view_filters=None,
    )
    total_count = answer.meta.records_returned()
    sample_genes = dedup_samples(answer.records, attrs, limit=sample_limit)

    read_to_cap = total_count > READ_CAP
    record_keys: frozenset[tuple[str, ...]] = frozenset()
    gene_ids: frozenset[str] = frozenset()
    organisms: list[OrganismShare] = []
    phyletic_resolution: PhyleticSelectionSummary | None = None
    if total_count > 0:
        org_field = None if attrs.organism is None else declared.get(attrs.organism)
        full_answer, organisms, phyletic_resolution = await asyncio.gather(
            _fetch_full_keys(site_id, spec, should_fetch=total_count <= READ_CAP),
            _organism_shares(site_id, spec, wire_params, org_field),
            _resolve_phyletic_summary(site_id, spec),
        )
        if full_answer is not None:
            record_keys = frozenset(
                tuple(part.value for part in record.id)
                for record in full_answer.records
                if record.id
            )
            gene_ids = frozenset(key[0] for key in record_keys if key and key[0])
    else:
        phyletic_resolution = await _resolve_phyletic_summary(site_id, spec)

    genome_percent = await _genome_percent(
        site_id, spec.record_type, total_count, organisms
    )
    flags = leaf_sanity_flags(
        total_count=total_count,
        genome_percent=genome_percent,
        organisms=organisms,
        read_to_cap=read_to_cap,
        expected_single_organism=_expects_single_organism(spec.parameters),
    )
    if total_count == 0:
        empty_note = await empty_filter_probe_note(
            site_id, spec.search_name, spec.record_type, wire_params, spec.parameters
        )
        if empty_note is not None:
            flags = [
                flag.model_copy(update={"message": f"{flag.message} {empty_note}"})
                if flag.kind == "empty_result"
                else flag
                for flag in flags
            ]

    return ProbedSearch(
        total_count=total_count,
        genome_percent=genome_percent,
        read_to_cap=read_to_cap,
        sample_genes=sample_genes,
        organisms=organisms,
        record_keys=record_keys,
        gene_ids=gene_ids,
        effective_params=wire_params,
        flags=flags,
        phyletic_resolution=phyletic_resolution,
    )


async def probe_search_answer(
    site_id: str,
    spec: VariantSpec,
    *,
    sample_limit: int = _DEFAULT_SAMPLE_LIMIT,
    extra_columns: Sequence[str] = (),
) -> ProbedSearch:
    """Probe one search against WDK's anonymous endpoints without creating a step."""
    if not (
        is_wdk_cache_configured()
        and is_cacheable_search(spec.search_name, spec.parameters)
    ):
        return await _probe_search_live(
            site_id,
            spec,
            sample_limit=sample_limit,
            extra_columns=extra_columns,
        )
    key_payload: JSONObject = {
        "record_type": spec.record_type,
        "search_name": spec.search_name,
        "parameters": dict(wire_map(spec.parameters)),
        "extra_columns": list(dict.fromkeys(extra_columns)),
        "sample_limit": sample_limit,
    }
    return await read_or_compute_cached(
        site_id=site_id,
        kind="probe",
        key_payload=key_payload,
        model_type=ProbedSearch,
        schema_version=_PROBE_CACHE_SCHEMA,
        compute=lambda: _probe_search_live(
            site_id,
            spec,
            sample_limit=sample_limit,
            extra_columns=extra_columns,
        ),
    )


async def fetch_sample_details(
    site_id: str,
    record_type: str,
    gene_ids: Sequence[str],
    *,
    extra_columns: Sequence[str] = (),
) -> list[DraftSampleRecord]:
    """Read display attributes for up to 12 gene IDs via GeneByLocusTag."""
    target_ids = list(dict.fromkeys(gene_ids))[:_DEFAULT_SAMPLE_LIMIT]
    if not target_ids:
        return []
    search_record_type = "transcript" if record_type == "gene" else record_type
    api = get_strategy_api(site_id)
    info = await api.get_record_type_info(search_record_type)
    declared = {field.name: field for field in info.attributes}
    attrs = select_attributes(search_record_type, declared, extra_columns)
    dataset_id = await api.create_dataset(
        WDKDatasetConfigIdList(
            source_type="idList",
            source_content=WDKDatasetIdListContent(ids=target_ids),
        )
    )
    answer = await get_wdk_client(site_id).run_search_report(
        search_record_type,
        "GeneByLocusTag",
        WDKSearchConfig(parameters={"ds_gene_ids": str(dataset_id)}),
        report_config={
            "attributes": list(attrs.all_valid),
            "pagination": {
                "offset": 0,
                "numRecords": len(target_ids) * _SAMPLE_OVERFETCH_FACTOR,
            },
        },
        view_filters=None,
    )
    return dedup_samples(answer.records, attrs, limit=len(target_ids))


__all__ = [
    "ProbedSearch",
    "fetch_sample_details",
    "probe_search_answer",
]
