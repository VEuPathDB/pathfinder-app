"""The uploads the criteria run on, by the id each binds: the one its
user-dataset parameter binds, or the one whose study its analysis reads."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from veupathdb.domain.parameters import SinglePickValue, StringValue
from veupathdb.wdk import WDKSearch
from veupathdb.wdk.vdi.client import VdiServiceError

from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.domain.unread import Unread
from strategist.services.strategies import bound_uploads
from strategist.services.strategies.bound_uploads import (
    uploads_run_on,
    uploads_the_specs_run_on,
)
from strategist.services.strategies.user_dataset_searches import OwnedUpload
from strategist.tests._support.bound_values import bound
from strategist.tests._support.qa_recording import qa_recording

_FIXTURES = Path(__file__).parents[3] / "fixtures" / "wdk"
_UPLOADS = [
    OwnedUpload(
        vdi_id="8c888994pI014", name="strategist-uat-genelist", type_name="genelist"
    ),
    OwnedUpload(
        vdi_id="sF88g1cwo00gw", name="strategist-uat-deseq", type_name="rnaseqrc"
    ),
]


def _searches() -> dict[str, WDKSearch]:
    raw = json.loads(
        qa_recording(_FIXTURES / "user_dataset_searches_plasmodb.json").read_text()
    )
    return {entry["urlSegment"]: WDKSearch.model_validate(entry) for entry in raw}


# The DESeq flow's step as it was built: the compute export on the upload's study.
_DESEQ = Criterion(
    id="step_cb47c568",
    text="Genes differentially expressed in strategist-uat-deseq using DESeq2.",
    search_name="GenesByEdaVizWithCompute",
    analysis=AnalysisBinding(
        dataset_id="EDAUD_sF88g1cwo00gw",
        method="DESeq",
        words="Genes that differ between Control and Treated",
    ),
)
_GENE_LIST = Criterion(
    id="c_list",
    text="genes in my gene list",
    search_name="GenesByUserDatasetGeneList",
    resolved_params=bound(
        {"geneListUserDataset": SinglePickValue(value="8c888994pI014")}
    ),
)


def test_each_step_runs_on_the_upload_it_binds_or_reads() -> None:
    spec = OperationalSpec(goal="uploads", criteria=[_DESEQ, _GENE_LIST])

    assert uploads_run_on(spec, _searches(), _UPLOADS) == {
        "EDAUD_sF88g1cwo00gw": _UPLOADS[1],
        "8c888994pI014": _UPLOADS[0],
    }


def test_an_upload_id_in_a_parameter_of_another_kind_is_no_upload() -> None:
    typed = Criterion(
        id="c_text",
        text="a text search",
        search_name="GenesByEdaVizWithCompute",
        resolved_params=bound({"eda_dataset_id": StringValue(value="8c888994pI014")}),
    )
    spec = OperationalSpec(goal="text", criteria=[typed])

    assert uploads_run_on(spec, _searches(), _UPLOADS) == {}


async def test_an_unreadable_upload_listing_leaves_each_bound_criterion_unread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _refused(site_id: str) -> list[OwnedUpload]:
        del site_id
        detail = "the listing did not load"
        raise VdiServiceError(detail)

    monkeypatch.setattr(bound_uploads, "owned_uploads", _refused)
    spec = OperationalSpec(goal="deseq", criteria=[_DESEQ])

    assert await uploads_the_specs_run_on("plasmodb", [spec], _searches()) == {
        "EDAUD_sF88g1cwo00gw": Unread(
            reason=(
                "your uploads were not read: External service error: VEuPathDB user "
                "datasets: the listing did not load"
            )
        )
    }


async def test_a_spec_on_no_upload_reads_no_listing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    listed: list[str] = []

    async def _listing(site_id: str) -> list[OwnedUpload]:
        listed.append(site_id)
        return list(_UPLOADS)

    monkeypatch.setattr(bound_uploads, "owned_uploads", _listing)
    public = _DESEQ.model_copy(
        update={
            "analysis": AnalysisBinding(
                dataset_id="DS_4902d9b7ec", words="a public study"
            )
        }
    )

    found = await uploads_the_specs_run_on(
        "plasmodb", [OperationalSpec(goal="public", criteria=[public])], _searches()
    )

    assert (found, listed) == ({}, [])


async def test_several_specs_read_the_listing_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    listed: list[str] = []

    async def _listing(site_id: str) -> list[OwnedUpload]:
        listed.append(site_id)
        return list(_UPLOADS)

    monkeypatch.setattr(bound_uploads, "owned_uploads", _listing)
    spec = OperationalSpec(goal="deseq", criteria=[_DESEQ])

    found = await uploads_the_specs_run_on("plasmodb", [spec, None, spec], _searches())

    assert (sorted(found), listed) == (["EDAUD_sF88g1cwo00gw"], ["plasmodb"])
