"""The organism vocabulary each site declared, as ``list_organisms`` recorded it."""

from __future__ import annotations

from pathlib import Path

import pytest
from veupathdb.model import CamelModel

from strategist.ai.lead import held_intent, organism_reader
from strategist.domain.strategy.named_taxa import OrganismTree, organism_trees
from strategist.services.audit import planning
from strategist.services.strategies import organism_params
from strategist.tests._support.qa_recording import qa_recording
from strategist.tests._support.recorded_searches import client_search, suite_search

_RECORDED = Path(__file__).resolve().parents[1] / "fixtures" / "organisms"
_TREES = {
    "vectorbase": "search_genes_by_orthologs_vectorbase",
    "piroplasmadb": "search_genes_by_taxon_piroplasmadb",
}


class RecordedOrganisms(CamelModel):
    site: str
    recorded_on: str
    source: str
    organisms: list[str]


def recorded_organisms(site_id: str) -> list[str]:
    """Every organism the site declared on the day of the recording."""
    path = qa_recording(_RECORDED / f"{site_id}.json")
    return RecordedOrganisms.model_validate_json(path.read_text()).organisms


def recorded_organism_tree(site_id: str) -> OrganismTree | None:
    """The organism tree of a search recorded on the site, if any."""
    if site_id == "plasmodb":
        return organism_trees(client_search("search_genes_by_taxon"))["organism"]
    if site_id not in _TREES:
        return None
    return organism_trees(suite_search(_TREES[site_id]))["organism"]


def serve_recorded_organisms(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Serve the classification gate each site's recording; each read is recorded."""
    reads: list[str] = []

    async def _organisms(site_id: str) -> list[str]:
        reads.append(site_id)
        return recorded_organisms(site_id)

    async def _tree(site_id: str) -> OrganismTree | None:
        return recorded_organism_tree(site_id)

    monkeypatch.setattr(held_intent, "list_organisms", _organisms)
    monkeypatch.setattr(organism_reader, "site_organism_tree", _tree)
    return reads


def serve_planned_organisms(monkeypatch: pytest.MonkeyPatch) -> None:
    """Serve the audit planner and the organism-tree reader each recorded site's
    organisms, and none elsewhere."""

    async def _organisms(site_id: str) -> list[str]:
        if not (_RECORDED / f"{site_id}.json").exists():
            return []
        return recorded_organisms(site_id)

    monkeypatch.setattr(planning, "list_organisms", _organisms)
    monkeypatch.setattr(organism_params, "list_organisms", _organisms)
