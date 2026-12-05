from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from veupathdb.wdk import WDKSearchResponse
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import OrganismHolders

from strategist.services.site_routes import new_conversation_url, portal_site_id
from strategist.services.strategies import commit_tree
from strategist.tests._support.explore_turns import ExploreDoubles
from strategist.tests._support.organism_holders import held_as
from strategist.tests._support.qa_recording import client_recording
from strategist.tests._support.refused_organism import refusal_naming
from strategist.tests.unit.ai._single_thread import (
    SingleThread,
    mock_turn,
    stub_api,
)
from strategist.tests.unit.ai._single_turns import empty_strategy
from strategist_scripted.models.single_arcs import SINGLE_BUILD_ARC

__all__ = ["mock_turn", "stub_api"]

_ORTHOLOGS = WDKSearchResponse.model_validate(
    client_recording("search_genes_by_orthologs").json_body()
).search_data
_TOXO = "Toxoplasma gondii ME49"


@pytest.mark.usefixtures("stub_api")
async def test_a_write_refused_for_an_organism_toxodb_holds_links_toxodb(
    mock_turn: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    refusal = refusal_naming("organism", _TOXO)

    async def _refuse(*_args: Any, **_kwargs: Any) -> None:
        raise refusal

    monkeypatch.setattr(commit_tree, "validate_parameters", _refuse)
    monkeypatch.setattr(
        catalog, "read_search_definition", AsyncMock(return_value=_ORTHOLOGS)
    )
    monkeypatch.setattr(
        catalog,
        "sites_holding_organisms",
        held_as(OrganismHolders(sites=["toxodb"])),
    )

    await SingleThread(empty_strategy()).send(
        user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]"
    )

    links = mock_turn.of_type("data-reply-links")[-1]["data"]["links"]
    assert links == [
        new_conversation_url("toxodb"),
        new_conversation_url(portal_site_id()),
    ]
