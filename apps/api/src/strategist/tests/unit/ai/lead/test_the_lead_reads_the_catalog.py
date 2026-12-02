from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic_ai import Tool
from veupathdb.domain.parameters import VocabOption
from veupathdb.wdk import WDKSearch
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import (
    ParameterInfo,
    SearchInspection,
    SearchMatch,
    SearchOverviewResult,
)

from strategist.ai.explore import explore_tools
from strategist.ai.lead import lead_catalog_reads
from strategist.ai.lead.dispatch_context import inner_context
from strategist.ai.lead.lead_agent import build_lead_agent
from strategist.ai.tools.standalone import catalog_discovery
from strategist.ai.tools.standalone.catalog import search_for_searches
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.sub_agents import agent_tool_names
from strategist.tests._support.tool_names import foreign_names

_PFAM = "GenesByPfamDomain"
_DOMAINS = "domain_typeahead"
_ARGUMENT = re.compile(r"^ {4}(\w+):", re.MULTILINE)
_SHARED: dict[str, Callable[..., object]] = {
    "search_for_searches": search_for_searches,
    "get_search_overview": catalog_discovery.get_search_overview,
    "get_parameter_options": catalog_discovery.get_parameter_options,
}
_DOMAIN_SEARCH = SearchMatch(
    name=_PFAM,
    display_name="Pfam Domain",
    description="Find genes by Pfam domain",
    record_type="transcript",
    relevance=1.0,
    semantic_similarity=0.72,
)
_POLAR_TUBE = ParameterInfo(
    name=_DOMAINS,
    display_name="Pfam Domain(s)",
    type="multi-pick-vocabulary",
    required=True,
    is_visible=True,
    site_set=False,
    help="",
    allowed_values=[
        VocabOption(
            value="PF17022",
            display="PF17022 : Polar tube protein 2 from Microsporidia",
        )
    ],
)
_OVERVIEW = SearchOverviewResult(
    search_name=_PFAM,
    display_name="Pfam Domain",
    description="Find genes by Pfam domain",
    record_type="transcript",
)
_INSPECTION = SearchInspection(
    record_type="transcript",
    definition=WDKSearch(
        url_segment=_PFAM,
        display_name="Pfam Domain",
        description="Find genes by Pfam domain",
    ),
    overview=_OVERVIEW,
)


def _seen(tool: Tool[Any]) -> str:
    schema = json.dumps(tool.tool_def.parameters_json_schema)
    return f"{tool.description or ''}\n{schema}"


def _arguments(tool: Tool[Any]) -> set[str]:
    _, _, args = (inspect.getdoc(tool.function) or "").partition("Args:")
    return set(_ARGUMENT.findall(args))


def test_the_lead_holds_the_three_catalog_reads() -> None:
    assert set(_SHARED) <= agent_tool_names(build_lead_agent())


def test_the_lead_catalog_reads_carry_their_own_words() -> None:
    explore_words = {t.name: t.description for t in explore_tools.catalog_reads()}
    for tool in lead_catalog_reads.catalog_reads():
        properties = set(tool.tool_def.parameters_json_schema["properties"])
        assert tool.description != Tool(_SHARED[tool.name]).description, tool.name
        assert tool.description != explore_words[tool.name], tool.name
        assert _arguments(tool) == properties, tool.name


def test_no_lead_catalog_read_names_a_tool_the_lead_lacks() -> None:
    lead = build_lead_agent()

    foreign = {
        tool.name: found
        for tool in lead_catalog_reads.catalog_reads()
        if (found := foreign_names(_seen(tool), lead))
    }

    assert foreign == {}


@pytest.fixture
def pfam_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        catalog, "search_for_searches", AsyncMock(return_value=[_DOMAIN_SEARCH])
    )
    monkeypatch.setattr(
        catalog, "rank_experiments_elsewhere", AsyncMock(return_value=[])
    )
    monkeypatch.setattr(catalog, "get_raw_searches", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        catalog_discovery, "inspect_search", AsyncMock(return_value=_INSPECTION)
    )
    monkeypatch.setattr(
        catalog_discovery,
        "read_parameter_options",
        AsyncMock(return_value=_POLAR_TUBE),
    )


@pytest.mark.usefixtures("pfam_catalog")
async def test_the_lead_finds_the_searches_the_shared_read_finds() -> None:
    ctx = lead_run_context(site_id="microsporidiadb", tool_call_id="call_1")

    lead = await lead_catalog_reads.search_for_searches(
        ctx, "Pfam domain polar tube protein", "transcript"
    )
    shared = await search_for_searches(
        inner_context(ctx), "Pfam domain polar tube protein", "transcript"
    )

    assert lead.return_value == shared.return_value
    assert _PFAM in json.dumps(lead.return_value)


@pytest.mark.usefixtures("pfam_catalog")
async def test_the_lead_reads_the_overview_the_shared_read_reads() -> None:
    ctx = lead_run_context(site_id="microsporidiadb", tool_call_id="call_1")

    lead = await lead_catalog_reads.get_search_overview(ctx, _PFAM)
    shared = await catalog_discovery.get_search_overview(inner_context(ctx), _PFAM)

    assert lead.return_value == shared.return_value == _OVERVIEW


@pytest.mark.usefixtures("pfam_catalog")
async def test_the_lead_reads_the_entry_the_shared_read_reads() -> None:
    ctx = lead_run_context(site_id="microsporidiadb", tool_call_id="call_1")

    lead = await lead_catalog_reads.get_parameter_options(
        ctx, _PFAM, _DOMAINS, query="polar tube protein"
    )
    shared = await catalog_discovery.get_parameter_options(
        inner_context(ctx), _PFAM, _DOMAINS, query="polar tube protein"
    )

    assert lead.return_value == shared.return_value == _POLAR_TUBE
