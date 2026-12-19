from __future__ import annotations

from veupathdb.domain import SearchContext
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import (
    eda_backed_search,
    get_discovery_service,
    list_eda_backed,
)

from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS


async def _definition(site_id: str, search_name: str) -> WDKSearch:
    details = await get_discovery_service().get_search_details(
        SearchContext(site_id, TRANSCRIPT_RECORD_CLASS, search_name)
    )
    return details.search_data


async def dataset_export_search(
    site_id: str, dataset_id: str, *, is_compute_backed: bool
) -> WDKSearch | None:
    for listed in await list_eda_backed(site_id):
        if listed.is_compute_backed != is_compute_backed or not listed.reads_the_spec:
            continue
        definition = await _definition(site_id, listed.search_name)
        described = eda_backed_search(definition)
        if described is not None and described.default_dataset_id == dataset_id:
            return definition
    return None
