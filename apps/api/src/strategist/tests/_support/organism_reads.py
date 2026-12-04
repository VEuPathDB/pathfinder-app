"""The catalog reads that mark a search's organism and assay, served offline."""

from __future__ import annotations

from collections.abc import Collection, Mapping

import pytest
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKRecordType, WDKSearch

from strategist.domain.strategy.organism_scope import SiteTaxa
from strategist.services.strategies import (
    organism_params,
    search_sheets,
)

# The transcript record type as every genomic site publishes it.
TRANSCRIPT = WDKRecordType(
    url_segment="transcript",
    display_name="Gene",
    display_name_plural="Genes",
    short_display_name="Gene",
)


# The parameter each search marks as its organism, as plasmodb and vectorbase
# answer it; a search not named here marks none.
MARKS = {
    "GenesByTaxon": "organism",
    "GenesByOrthologs": "organism",
    "GenesWithSignalPeptide": "organism",
    "GenesByTransmembraneDomains": "organism",
    "GenesByExportPrediction": "organism",
    "GenesByGoTerm": "organism",
    "GenesByMolecularWeight": "organism",
    "GenesByText": "text_search_organism",
    "GenesByNgsSnps": "organismSinglePick",
    "GenesByLocation": "organismSinglePick",
    "GenesByGeneModelChars": "organism_select_none",
    "GenesByMassSpec": "ms_assay",
}

# The organisms of the one dataset that names each search, as cryptodb and
# amoebadb answer it; a search not named here runs on no one dataset.
DATASETS = {
    "GenesByRNASeqchomTU502_Widmer_oocysts_ebi_rnaSeq_RSRCPercentile": [
        "Cryptosporidium hominis TU502"
    ],
    "GenesByRNASeqehisHM1IMSS_Trophozoite_transcriptome_ebi_rnaSeq_RSRCPercentile": [
        "Entamoeba histolytica HM-1:IMSS"
    ],
}


# Two strains of toxodb, and the toxodb study of the first of them.
ME49 = "Toxoplasma gondii ME49"
GT1 = "Toxoplasma gondii GT1"
ME49_STUDY = "DS_749cb10dcf"
# A dataset id the catalog publishes no record for.
UNKNOWN_STUDY = "DS_0000000000"

# The organisms of each study the catalog publishes a dataset record for, as
# toxodb publishes them.
STUDIES: dict[str, list[str]] = {ME49_STUDY: [ME49]}


def serve_catalog_marks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer the organism parameter of each search from ``MARKS``, the
    organisms of the dataset it runs on from ``DATASETS`` and the organisms of
    a study from ``STUDIES``. No search sheet is served: a test that reads one
    serves it."""

    async def _listed(_site: str, names: Collection[str]) -> dict[str, str]:
        return dict.fromkeys(names, "transcript")

    async def _marked(_site: str, _record_type: str, search_name: str) -> str | None:
        return MARKS.get(search_name)

    async def _datasets(_site: str, search_name: str) -> list[str]:
        return DATASETS.get(search_name, [])

    monkeypatch.setattr(organism_params, "search_record_types", _listed)
    monkeypatch.setattr(organism_params, "organism_parameter", _marked)
    monkeypatch.setattr(organism_params, "dataset_organisms", _datasets)

    async def _study(_site: str, dataset_id: str) -> list[str]:
        return STUDIES.get(dataset_id, [])

    monkeypatch.setattr(organism_params, "study_organisms", _study)

    async def _no_sheet(_site: str, _record_type: str, search_name: str) -> WDKSearch:
        msg = f"the unit tier serves no sheet for {search_name}"
        raise WDKError(msg)

    monkeypatch.setattr(search_sheets, "search_record_types", _listed)
    monkeypatch.setattr(search_sheets, "read_search_definition", _no_sheet)


def serve_organism_trees(
    monkeypatch: pytest.MonkeyPatch, taxa: Mapping[str, frozenset[str]]
) -> list[dict[str, str]]:
    """Answer each read of a site's organism trees with ``taxa``, the organisms
    under each entry. Each read is recorded as the organism parameters it named."""
    read: list[dict[str, str]] = []

    async def _taxa(site_id: str, organism_params: Mapping[str, str]) -> SiteTaxa:
        del site_id
        read.append(dict(organism_params))
        return SiteTaxa(under=taxa)

    monkeypatch.setattr(organism_params, "organism_taxa", _taxa)
    return read
