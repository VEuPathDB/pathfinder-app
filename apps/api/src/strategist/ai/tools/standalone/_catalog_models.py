"""Catalog-related response models and helpers."""

from __future__ import annotations

from veupathdb.wdk import WDKSearch

from strategist.ai.agents.state import AgentToolState, SearchOverview
from strategist.domain.search_names import search_display_name


def _search_overview_of(search: WDKSearch, record_type: str) -> SearchOverview:
    """The discovery-gate entry for a search, from its expanded WDK definition."""
    bindable = [p for p in search.parameters or [] if p.bindable]
    return SearchOverview(
        search_name=search.url_segment,
        display_name=search_display_name(search),
        record_type=record_type,
        description=search.description or search.summary,
        parameter_names=[p.name for p in bindable],
        required_params=[p.name for p in bindable if p.required],
    )


def register_search(state: AgentToolState, search: WDKSearch, record_type: str) -> None:
    """Register a search in the discovery gate when nothing registered it yet."""
    if state.get_overview(search.url_segment) is not None:
        return
    state.register_search(search.url_segment, _search_overview_of(search, record_type))
