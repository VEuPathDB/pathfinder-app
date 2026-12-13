"""Anonymous AnswerService probe and sample-details reader for drafted searches."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb import strip_html_tags
from veupathdb.domain.parameters import (
    MultiPickValue,
    ParamValue,
    SinglePickValue,
    StringValue,
    wire_map,
)
from veupathdb.wdk import (
    WDKAttributeField,
    WDKDatasetConfigIdList,
    WDKDatasetIdListContent,
    WDKRecordInstance,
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
from veupathdb_mcp.wdk import count_search_answer, extract_pk

from strategist.domain.strategy.draft import (
    DraftFlag,
    DraftSampleRecord,
    OrganismShare,
    leaf_sanity_flags,
)
from strategist.services.experiment.tally_rows import distribution_rows
from strategist.services.experiment.variant_comparison import (
    READ_CAP,
    VariantSpec,
    run_variant_search,
)
from strategist.services.gene_records.attributes import product_attribute
from strategist.services.strategies.filter_summary import empty_filter_probe_note
from strategist.services.strategies.sheet_params import catalog_search_definition

_BY_VALUE = "byValue"
_DEFAULT_SAMPLE_LIMIT = 12
_ORGANISM_SEARCH = "GenesByTaxon"
_SAMPLE_OVERFETCH_FACTOR = 3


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


@dataclass(frozen=True, slots=True)
class _SelectedAttributes:
    product: str | None
    gene_name: str | None
    organism: str | None
    extras: tuple[str, ...]
    all_valid: tuple[str, ...]


def _select_attributes(
    record_type: str,
    declared: Mapping[str, WDKAttributeField],
    extra_columns: Sequence[str],
) -> _SelectedAttributes:
    prod_candidate = product_attribute(record_type)
    prod_attr = (
        prod_candidate
        if prod_candidate and prod_candidate in declared
        else ("product" if "product" in declared else None)
    )
    name_attr = (
        "gene_name"
        if "gene_name" in declared
        else ("name" if "name" in declared else None)
    )
    org_attr = (
        "organism_full"
        if "organism_full" in declared
        else ("organism" if "organism" in declared else None)
    )
    base = [attr for attr in (prod_attr, name_attr, org_attr) if attr is not None]
    extras = tuple(
        col
        for col in dict.fromkeys(extra_columns)
        if col in declared and col not in base
    )
    return _SelectedAttributes(
        product=prod_attr,
        gene_name=name_attr,
        organism=org_attr,
        extras=extras,
        all_valid=(*base, *extras),
    )


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = strip_html_tags(value).strip()
    return cleaned or None


def _sample_record(
    gene_id: str, record: WDKRecordInstance, attrs: _SelectedAttributes
) -> DraftSampleRecord:
    extra = {
        col: cleaned
        for col in attrs.extras
        if (cleaned := _clean_text(record.attribute_text(col))) is not None
    }
    return DraftSampleRecord(
        gene_id=gene_id,
        gene_name=_clean_text(
            None if attrs.gene_name is None else record.attribute_text(attrs.gene_name)
        ),
        product=_clean_text(
            None if attrs.product is None else record.attribute_text(attrs.product)
        ),
        organism=_clean_text(
            None if attrs.organism is None else record.attribute_text(attrs.organism)
        ),
        extra=extra,
    )


def _dedup_samples(
    records: Sequence[WDKRecordInstance],
    attrs: _SelectedAttributes,
    *,
    limit: int,
) -> list[DraftSampleRecord]:
    by_id: dict[str, DraftSampleRecord] = {}
    for record in records:
        gene_id = extract_pk(record)
        if not gene_id or gene_id in by_id:
            continue
        by_id[gene_id] = _sample_record(gene_id, record, attrs)
        if len(by_id) >= limit:
            break
    return list(by_id.values())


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


async def _genome_percent(
    site_id: str,
    record_type: str,
    total_count: int,
    organisms: Sequence[OrganismShare],
) -> float | None:
    if record_type != "transcript" or len(organisms) != 1:
        return None
    genome_total = await count_search_answer(
        site_id,
        "transcript",
        _ORGANISM_SEARCH,
        {"organism": MultiPickValue(values=[organisms[0].organism])},
    )
    if genome_total is None or genome_total <= 0:
        return None
    return round((total_count / genome_total) * 100.0, 2)


async def probe_search_answer(
    site_id: str,
    spec: VariantSpec,
    *,
    sample_limit: int = _DEFAULT_SAMPLE_LIMIT,
    extra_columns: Sequence[str] = (),
) -> ProbedSearch:
    """Probe one search against WDK's anonymous endpoints without creating a step."""
    info = await get_strategy_api(site_id).get_record_type_info(spec.record_type)
    declared = {field.name: field for field in info.attributes}
    attrs = _select_attributes(spec.record_type, declared, extra_columns)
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
    sample_genes = _dedup_samples(answer.records, attrs, limit=sample_limit)

    read_to_cap = total_count > READ_CAP
    record_keys: frozenset[tuple[str, ...]] = frozenset()
    gene_ids: frozenset[str] = frozenset()
    if 0 < total_count <= READ_CAP:
        full_answer = await run_variant_search(
            site_id, spec, attributes=(), every_transcript=True
        )
        record_keys = frozenset(
            tuple(part.value for part in record.id)
            for record in full_answer.records
            if record.id
        )
        gene_ids = frozenset(key[0] for key in record_keys if key and key[0])

    organisms: list[OrganismShare] = []
    if total_count > 0:
        org_field = None if attrs.organism is None else declared.get(attrs.organism)
        organisms = await _organism_shares(site_id, spec, wire_params, org_field)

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
    phyletic_resolution: PhyleticSelectionSummary | None = None
    if spec.search_name == PHYLETIC_PROFILE_SEARCH:
        definition = await catalog_search_definition(
            site_id, spec.record_type, spec.search_name
        )
        tree = await phyletic_tree_for_search(site_id, definition)
        if tree is not None:
            phyletic_resolution = describe_phyletic_selection(
                tree,
                _text_param(spec.parameters, "included_species"),
                _text_param(spec.parameters, "excluded_species"),
            )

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
    attrs = _select_attributes(search_record_type, declared, extra_columns)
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
    return _dedup_samples(answer.records, attrs, limit=len(target_ids))


__all__ = [
    "ProbedSearch",
    "fetch_sample_details",
    "probe_search_answer",
]
