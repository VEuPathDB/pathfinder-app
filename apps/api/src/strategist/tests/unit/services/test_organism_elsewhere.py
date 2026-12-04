from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from veupathdb.wdk import WDKSearchResponse
from veupathdb_mcp import catalog

from strategist.services.strategies.organism_elsewhere import (
    ElsewhereRoute,
    elsewhere_route,
)
from strategist.tests._support.qa_recording import client_recording
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests._support.refused_organism import refusal_naming

_ORTHOLOGS = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_orthologs").json_body()
).search_data
_TOXO = "Toxoplasma gondii ME49"


async def test_an_organism_two_other_sites_hold_routes_to_the_portal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=["toxodb", "veupathdb"])
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)

    route = await elsewhere_route(
        "plasmodb", _ORTHOLOGS, refusal_naming("organism", _TOXO)
    )

    holders.assert_awaited_once_with(_TOXO)
    assert route == ElsewhereRoute(
        param="organism",
        value=_TOXO,
        sites=["toxodb", "veupathdb"],
        sentence=(
            "Transform by Orthology on plasmodb reaches Haemoproteidae and "
            "Plasmodiidae; a transform to Toxoplasma gondii ME49 runs on the "
            "VEuPathDB portal, where one strategy holds both organisms. This needs "
            "the VEuPathDB Portal, where one strategy holds both organisms. [Open a "
            "new conversation there](https://qa.veupathdb.org/veupathdb.qa/app/"
            "strategist/conversation); this conversation stays on PlasmoDB. Save the "
            "result there as a gene set, and a conversation on PlasmoDB can start "
            "from its PlasmoDB genes."
        ),
    )


async def test_an_organism_only_this_site_holds_has_no_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        catalog, "sites_holding_organism", AsyncMock(return_value=["plasmodb"])
    )

    route = await elsewhere_route(
        "plasmodb", _ORTHOLOGS, refusal_naming("organism", _TOXO)
    )

    assert route is None


async def test_a_search_with_no_input_step_has_no_route(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holders = AsyncMock(return_value=["toxodb"])
    monkeypatch.setattr(catalog, "sites_holding_organism", holders)

    route = await elsewhere_route(
        "plasmodb",
        suite_search("search_genes_by_taxon"),
        refusal_naming("organism", _TOXO),
    )

    assert route is None
    holders.assert_not_awaited()
