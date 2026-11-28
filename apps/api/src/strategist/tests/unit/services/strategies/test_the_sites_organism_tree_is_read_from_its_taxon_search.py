"""The site's organism tree is the organism parameter of its taxon search."""

from __future__ import annotations

from collections.abc import Collection

import pytest
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import TAXON_SEARCH

from strategist.services.strategies import organism_params
from strategist.services.strategies.organism_params import (
    listed_organisms,
    site_organism_tree,
)
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests.unit.ai.lead._orthomcl_singletons import taxonomy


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


async def test_the_site_lists_its_organisms_and_the_taxa_of_its_tree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, {TAXON_SEARCH: "sequence"})

    async def _organisms(site_id: str) -> list[str]:
        del site_id
        return ["Culex pipiens pallens TS"]

    monkeypatch.setattr(organism_params, "list_organisms", _organisms)

    site = await listed_organisms("vectorbase")

    assert (site.entries, site.under("Culicidae")) == (
        ["Culex pipiens pallens TS"],
        ["Culex pipiens pallens TS"],
    )


async def test_a_site_with_no_taxon_search_lists_the_taxa_of_its_taxonomy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _serve(monkeypatch, {})

    async def _organisms(site_id: str) -> list[str]:
        del site_id
        return []

    async def _taxonomy(site_id: str) -> PhyleticTree:
        del site_id
        return taxonomy()

    monkeypatch.setattr(organism_params, "list_organisms", _organisms)
    monkeypatch.setattr(organism_params, "ortho_taxonomy", _taxonomy)

    site = await listed_organisms("orthomcl")

    assert (site.entries, site.listed()[:2]) == ([], ["Apicomplexa", "Plasmodium"])
