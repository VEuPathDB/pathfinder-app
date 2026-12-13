"""Unit tests for EDA name-fallback search when the semantic study index is absent."""

from __future__ import annotations

import pytest
from veupathdb.eda import EdaPermissionEntry, EdaStudyOverview

from strategist.services.eda import catalog


def _study(
    study_id: str,
    dataset_id: str,
    display_name: str,
    *,
    short_display_name: str = "",
    description: str = "",
) -> EdaStudyOverview:
    return EdaStudyOverview.model_validate(
        {
            "id": study_id,
            "datasetId": dataset_id,
            "sha1hash": f"sha_{study_id}",
            "sourceType": "curated",
            "displayName": display_name,
            "shortDisplayName": short_display_name,
            "description": description,
        }
    )


def _perm(study_id: str, display_name: str) -> EdaPermissionEntry:
    return EdaPermissionEntry.model_validate(
        {
            "studyId": study_id,
            "displayName": display_name,
            "actionAuthorization": {
                "studyMetadata": True,
                "subsetting": True,
                "resultsAll": True,
            },
        }
    )


def _install_catalog(monkeypatch: pytest.MonkeyPatch) -> None:
    studies = [
        _study(
            "STUDY_5dacfed867",
            "DS_66f9e70b8a",
            "Female and male gametocyte transcriptomes",
            short_display_name="Lasonder gametocytes",
            description="RNA-seq across female gametocyte, male gametocyte, and asexual stages.",
        ),
        _study(
            "STUDY_piggybac",
            "DS_70dd50fed7",
            "Genome-wide insertional mutagenesis in Plasmodium falciparum",
            short_display_name="piggyBac essentiality",
            description="Mutagenesis Index Score (MIS) and MFS essentiality screen.",
        ),
        _study(
            "STUDY_other",
            "DS_other",
            "Heat shock stress response",
            description="Transcriptomic response after heat shock.",
        ),
    ]
    perms = {study.dataset_id: _perm(study.id, study.display_name) for study in studies}

    async def _list(_site_id: str) -> list[EdaStudyOverview]:
        return studies

    async def _perms(_site_id: str) -> dict[str, EdaPermissionEntry]:
        return perms

    async def _unbuilt() -> bool:
        return False

    async def _sites(dataset_ids: list[str]) -> dict[str, list[str]]:
        return {dataset_id: ["plasmodb"] for dataset_id in dataset_ids}

    monkeypatch.setattr(catalog, "list_studies", _list)
    monkeypatch.setattr(catalog, "_permissions", _perms)
    monkeypatch.setattr(catalog, "study_index_is_built", _unbuilt)
    monkeypatch.setattr(catalog, "sites_publishing", _sites)


async def test_search_studies_fallback_matches_study_id_dataset_id_and_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Name-fallback search resolves exact IDs, tokenized phrases, and empty queries."""
    _install_catalog(monkeypatch)

    by_study_id = await catalog.search_studies(
        "plasmodb", "Lasonder dataset STUDY_5dacfed867"
    )
    assert by_study_id.ranking == "name"
    assert by_study_id.cards[0].study_id == "STUDY_5dacfed867"

    by_dataset_id = await catalog.search_studies("plasmodb", "DS_70dd50fed7")
    assert by_dataset_id.cards[0].dataset_id == "DS_70dd50fed7"

    by_tokens = await catalog.search_studies(
        "plasmodb",
        "piggyBac essentiality Mutagenesis Index Score Plasmodium falciparum 3D7",
    )
    assert by_tokens.cards[0].dataset_id == "DS_70dd50fed7"

    unrelated = await catalog.search_studies("plasmodb", "zzzz_no_such_study")
    assert unrelated.cards == []

    empty = await catalog.search_studies("plasmodb", "", limit=2)
    assert [card.display_name for card in empty.cards] == [
        "Female and male gametocyte transcriptomes",
        "Genome-wide insertional mutagenesis in Plasmodium falciparum",
    ]
