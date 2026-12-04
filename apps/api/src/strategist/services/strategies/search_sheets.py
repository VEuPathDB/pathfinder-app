from __future__ import annotations

from collections.abc import Collection

from assistant_core.platform.logging import get_logger
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import WDKSearch
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import read_search_definition

from strategist.services.strategies.record_classes import search_record_types

logger = get_logger(__name__)


async def _definition(
    site_id: str, record_type: str, search_name: str
) -> WDKSearch | None:
    try:
        return await read_search_definition(site_id, record_type, search_name)
    except (VEuPathDBError, OSError) as exc:
        logger.warning(
            "search sheet unreadable", search_name=search_name, error=str(exc)
        )
        return None


def radio_halves(definition: WDKSearch) -> dict[str, str]:
    return {
        pair.vocabulary: pair.free_text
        for pair in catalog.radio_pairs(definition.properties)
    }


async def radio_pairs_of(
    site_id: str, search_names: Collection[str]
) -> dict[str, dict[str, str]]:
    listed = await search_record_types(site_id, sorted(set(search_names)))
    found: dict[str, dict[str, str]] = {}
    for name, record_type in sorted(listed.items()):
        definition = await _definition(site_id, record_type, name)
        pairs = {} if definition is None else radio_halves(definition)
        if pairs:
            found[name] = pairs
    return found


__all__ = [
    "radio_halves",
    "radio_pairs_of",
]
