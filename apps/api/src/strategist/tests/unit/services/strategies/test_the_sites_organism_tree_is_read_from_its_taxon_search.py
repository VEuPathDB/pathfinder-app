"""The site's organism tree is the organism parameter of its taxon search."""

from __future__ import annotations

from collections.abc import Collection

import pytest
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import TAXON_SEARCH

from strategist.services.strategies import organism_params
from strategist.services.strategies.organism_params import site_organism_tree
from strategist.tests._support.recorded_searches import suite_search


def _serve(monkeypatch: pytest.MonkeyPatch, listed: dict[str, str]) -> list[str]:
    read: list[str] = []

    async def _listed(site_id: str, names: Collection[str]) -> dict[str, str]:
        del site_id
        return {name: listed[name] for name in names if name in listed}

    async def _definition(site_id: str, record_type: str, name: str) -> WDKSearch:
        read.append(f"{site_id}:{record_type}:{name}")
        return suite_search("search_genes_by_orthologs_vectorbase")

    monkeypatch.setattr(organism_params, "search_record_types", _listed)
    monkeypatch.setattr(organism_params, "read_search_definition", _definition)
    return read


async def test_the_tree_holds_the_organisms_under_each_taxon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = _serve(monkeypatch, {TAXON_SEARCH: "sequence"})

    tree = await site_organism_tree("vectorbase")

    culicidae = None if tree is None else len(tree.parents["Culicidae"])
    assert (culicidae, read) == (
        55,
        [f"vectorbase:sequence:{TAXON_SEARCH}"],
    )


async def test_a_site_that_lists_no_taxon_search_has_no_tree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = _serve(monkeypatch, {})

    assert (await site_organism_tree("orthomcl"), read) == (None, [])
