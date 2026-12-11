"""Catalog search resolution without creating a step: unlisted searches look up
candidates via catalog search, and domain shown-records preserve history."""

from __future__ import annotations

from dataclasses import dataclass, field
from unittest.mock import AsyncMock

import pytest
from pydantic_ai.exceptions import ModelRetry
from veupathdb.wdk import WDKAnswer, WDKSearchConfig
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import ResolveContext, SearchMatch, SearchNarrowing

from strategist.ai.tools.standalone.search_reads import build_search
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.record_facts import SourceFact
from strategist.services.experiment import variant_comparison
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.services.gene_records.read import gene_record_url
from strategist.tests._support.record_classes import serve_record_classes
from strategist.tests._support.run_context import lead_run_context

_SAMPLED = [
    "TcIL3000_0_26385",
    "TcIL3000_0_50050",
]
_SHOWN = [
    SourceFact(url=gene_record_url("tritrypdb", g), record_id=g) for g in _SAMPLED
]


@dataclass
class _Reports:
    ran: list[tuple[str, dict[str, str]]] = field(default_factory=list)

    async def run_search_report(
        self,
        record_type: str,
        search_name: str,
        search_config: WDKSearchConfig,
        *,
        report_config: object,
        view_filters: object,
    ) -> WDKAnswer:
        del record_type, report_config, view_filters
        self.ran.append((search_name, dict(search_config.parameters)))
        pytest.fail("Should not run report for unlisted search")


@pytest.fixture
def reports(monkeypatch: pytest.MonkeyPatch) -> _Reports:
    served = _Reports()
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: served)
    serve_record_classes(monkeypatch)
    return served


async def test_a_search_the_catalog_does_not_list_names_what_the_lookup_finds(
    reports: _Reports, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, list[str] | None]] = []

    async def _lookup(
        _site_id: str,
        record_type: str | list[str] | None,
        query: str,
        *,
        about: ResolveContext | None,
        narrowing: SearchNarrowing,
        limit: int = 20,
    ) -> list[SearchMatch]:
        del record_type, about, limit
        asked.append((query, narrowing.keywords))
        return [
            SearchMatch(
                name="GenesByInterproDomain",
                display_name="InterPro Domain",
                description="Find genes by InterPro domain",
                record_type="transcript",
            )
        ]

    monkeypatch.setattr(catalog, "search_for_searches", _lookup)
    domain = VariantInput(
        label="Protein domain", search_name="GenesByProteinDomain", parameters={}
    )

    with pytest.raises(ModelRetry) as refused:
        await build_search(
            lead_run_context(), domain, record_type=TRANSCRIPT_RECORD_CLASS
        )

    assert asked == [("Genes By Protein Domain", ["GenesByProteinDomain"])]
    assert str(refused.value) == (
        "plasmodb lists no search GenesByProteinDomain (Protein domain). The "
        "catalog lookup for 'Genes By Protein Domain' finds: GenesByInterproDomain "
        "(InterPro Domain). Call again with one of these names. A search is "
        "absent from plasmodb only when this lookup finds none. Nothing was recorded."
    )
    assert reports.ran == []


async def test_an_unlisted_name_marks_the_turn_as_looked_up(
    reports: _Reports, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog, "search_for_searches", AsyncMock(return_value=[]))
    ctx = lead_run_context()
    domain = VariantInput(
        label="Protein domain", search_name="GenesByProteinDomain", parameters={}
    )

    with pytest.raises(ModelRetry):
        await build_search(ctx, domain, record_type=TRANSCRIPT_RECORD_CLASS)

    assert reports.ran == []


def test_a_facts_part_that_shows_no_record_keeps_the_earlier_records() -> None:
    ctx = lead_run_context()
    domain = ctx.deps.state.domain

    domain.record_shown(_SHOWN)
    domain.record_shown([])

    assert domain.shown_records == _SHOWN
