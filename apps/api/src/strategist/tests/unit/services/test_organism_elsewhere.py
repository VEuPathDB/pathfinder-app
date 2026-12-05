from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb.wdk import WDKSearchResponse
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import OrganismHolders

from strategist.platform.config import get_settings
from strategist.platform.library_refusals import FaultRow
from strategist.services.strategies.organism_elsewhere import elsewhere_route
from strategist.tests._support.qa_recording import client_recording
from strategist.tests._support.recorded_searches import suite_search

_ORTHOLOGS = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_orthologs").json_body()
).search_data
_TOXO = "Toxoplasma gondii ME49"
_TERM = FaultRow(param="organism", value=_TOXO)


async def test_an_organism_two_other_sites_hold_routes_to_veupathdb(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["toxodb", "cryptodb"]))
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)

    route = await elsewhere_route("plasmodb", _ORTHOLOGS, _TERM)

    holders.assert_awaited_once_with(
        _TOXO, budget_seconds=get_settings().site_preload_timeout_seconds
    )
    assert route == (
        "Transform by Orthology on plasmodb reaches Haemoproteidae and "
        f"Plasmodiidae. {_TOXO} is on ToxoDB and CryptoDB. VEuPathDB holds the "
        "genes of every genomics site, so one strategy there holds both "
        "organisms. [Open a new conversation there](https://qa.veupathdb.org/"
        "veupathdb.qa/app/strategist/conversation); this conversation stays on "
        "PlasmoDB. Save the result there as a gene set, and a conversation on "
        "PlasmoDB can start from its PlasmoDB genes."
    )


async def test_an_organism_only_this_site_holds_has_no_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["plasmodb"]))
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)

    route = await elsewhere_route("plasmodb", _ORTHOLOGS, _TERM)

    assert (route, holders.await_count) == (None, 1)


async def test_a_search_with_no_input_step_has_no_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=OrganismHolders(sites=["toxodb"]))
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)

    route = await elsewhere_route(
        "plasmodb",
        suite_search("search_genes_by_taxon"),
        _TERM,
    )

    assert (route, holders.await_count) == (None, 0)
