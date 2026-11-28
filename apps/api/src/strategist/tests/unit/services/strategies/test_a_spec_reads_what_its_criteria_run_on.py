"""A spec reads from the site what each criterion runs on: the type of the
upload it reads, the assay of the dataset record its study or search names, and
the trees its sheets draw."""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import MultiPickValue, SinglePickValue, StringValue
from veupathdb.testing.wdk_fixtures import load_recorded
from veupathdb.wdk import WDKSearch, WDKSearchResponse, phyletic_tree_of

from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.data_marks import DataMarks
from strategist.domain.strategy.named_taxa import organism_trees
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    SpecStructure,
    StructureNode,
    ValueSource,
)
from strategist.domain.strategy.spec_fold import fold_option_criteria
from strategist.domain.unread import Unread
from strategist.services.strategies import bound_uploads, data_marks
from strategist.services.strategies.data_marks import read_data_marks
from strategist.services.strategies.user_dataset_searches import OwnedUpload
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests._support.user_dataset_doubles import (
    UPLOAD_DATASET,
    user_dataset_sheets,
)

_PERCENTILE = "GenesByRNASeqpfal3D7_Gomez-Diaz_asexual_stages_ebi_rnaSeq_RSRCPercentile"


def _on(study: str, step_id: str) -> Criterion:
    return Criterion(
        id=step_id,
        text="genes the compute keeps",
        search_name="GenesByEdaVizWithCompute",
        analysis=AnalysisBinding(dataset_id=study, method="DESeq", words="DESeq"),
    )


async def test_each_criterion_is_marked_by_its_upload_its_study_or_its_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _uploads(site_id: str) -> list[OwnedUpload]:
        assert site_id == "plasmodb"
        return [
            OwnedUpload(
                vdi_id="sF88g1cwo00gw",
                name="strategist-uat-deseq",
                type_name="rnaseqrc",
            )
        ]

    monkeypatch.setattr(bound_uploads, "owned_uploads", _uploads)
    spec = OperationalSpec(
        goal="three kinds of data",
        criteria=[
            _on(UPLOAD_DATASET, "step_upload"),
            _on("DS_eeca6a5476", "step_study"),
            Criterion(id="step_pct", text="expressed", search_name=_PERCENTILE),
            Criterion(id="step_text", text="kinase", search_name="GenesByText"),
        ],
    )

    marks = await read_data_marks("plasmodb", [spec])

    assert marks == DataMarks(
        uploads={UPLOAD_DATASET: "rnaseqrc"},
        studies={"DS_eeca6a5476": "RNASeq"},
        searches={_PERCENTILE: "RNASeq"},
        read_for=frozenset({"GenesByEdaVizWithCompute", _PERCENTILE, "GenesByText"}),
    )


async def test_every_spec_named_is_read_and_no_spec_reads_nothing() -> None:
    first = OperationalSpec(
        goal="g", criteria=[Criterion(id="a", text="t", search_name=_PERCENTILE)]
    )
    second = OperationalSpec(
        goal="g",
        criteria=[Criterion(id="b", text="t", search_name="GenesByProfileSimilarity")],
    )

    assert (
        await read_data_marks("plasmodb", [first, None, second]),
        await read_data_marks("plasmodb", [None]),
    ) == (
        DataMarks(
            searches={
                _PERCENTILE: "RNASeq",
                "GenesByProfileSimilarity": "DNA Microarray Assay",
            },
            read_for=frozenset({_PERCENTILE, "GenesByProfileSimilarity"}),
        ),
        DataMarks(),
    )


async def test_a_catalog_that_does_not_answer_marks_its_searches_unread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _down(site_id: str, name: str) -> str | None:
        msg = f"{site_id} did not answer for {name}"
        raise OSError(msg)

    monkeypatch.setattr(data_marks, "dataset_assay", _down)
    spec = OperationalSpec(
        goal="g",
        criteria=[
            Criterion(id="a", text="t", search_name=_PERCENTILE),
            Criterion(id="b", text="t", search_name="GenesByText"),
        ],
    )

    marks = await read_data_marks("plasmodb", [spec])

    unread = Unread(
        reason=(
            "the site's catalog did not answer: plasmodb did not answer for "
            "GenesByRNASeqpfal3D7_Gomez-Diaz_asexual_stages_ebi_rnaSeq_RSRCPercentile"
        )
    )
    assert (marks.searches, marks.run_on(spec.criteria[1])) == (
        {"GenesByText": unread, _PERCENTILE: unread},
        unread,
    )


_TAXON = suite_search("search_genes_by_taxon_piroplasmadb")
_PATTERN = WDKSearchResponse.model_validate(
    load_recorded("search_genes_by_ortholog_pattern").json_body()
).search_data


def _stated(value: StringValue | MultiPickValue) -> BoundValue:
    return BoundValue(value=value, source="stated")


async def test_the_sheets_read_give_the_species_and_organism_trees(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _sheets(
        _site: str, _spec: OperationalSpec | None
    ) -> dict[str, WDKSearch]:
        return {"GenesByTaxon": _TAXON, "GenesByOrthologPattern": _PATTERN}

    monkeypatch.setattr(data_marks, "search_definitions", _sheets)
    spec = OperationalSpec(
        goal="g",
        criteria=[
            Criterion(
                id="c_taxon",
                text="genes of Babesia bovis",
                search_name="GenesByTaxon",
                organism_param="organism",
                resolved_params={
                    "organism": _stated(MultiPickValue(values=["Babesia bovis"]))
                },
            ),
            Criterion(
                id="c_pattern",
                text="orthologs in P. vivax",
                search_name="GenesByOrthologPattern",
                resolved_params={
                    "included_species": _stated(StringValue(value="pviv"))
                },
            ),
        ],
    )

    marks = await read_data_marks("piroplasmadb", [spec])

    assert (
        marks.organisms_under,
        marks.trees,
        marks.taxa.below("Babesia bovis"),
    ) == (
        organism_trees(_TAXON)["organism"].parents,
        {"GenesByOrthologPattern": phyletic_tree_of(_PATTERN.parameters or [])},
        frozenset({"Babesia bovis T2Bo"}),
    )


_GENE_LIST = "GenesByUserDatasetGeneList"


def _list_step(step_id: str, upload: str, source: ValueSource) -> Criterion:
    return Criterion(
        id=step_id,
        text="genes in my gene list",
        search_name=_GENE_LIST,
        resolved_params={
            "geneListUserDataset": BoundValue(
                value=SinglePickValue(value=upload), source=source
            )
        },
    )


async def test_a_folded_option_keeps_the_mark_of_the_upload_it_binds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sheets = user_dataset_sheets()

    async def _sheets(
        _site: str, _spec: OperationalSpec | None
    ) -> dict[str, WDKSearch]:
        return {_GENE_LIST: sheets[_GENE_LIST]}

    async def _uploads(_site: str) -> list[OwnedUpload]:
        return [
            OwnedUpload(
                vdi_id="8c888994pI014",
                name="strategist-uat-genelist",
                type_name="genelist",
            )
        ]

    monkeypatch.setattr(data_marks, "search_definitions", _sheets)
    monkeypatch.setattr(bound_uploads, "owned_uploads", _uploads)
    spec = OperationalSpec(
        goal="my list",
        criteria=[
            _list_step("c_list", "", "default"),
            _list_step("c_option", "8c888994pI014", "stated"),
        ],
        structure=SpecStructure(root=StructureNode(kind="leaf", criterion_id="c_list")),
    )

    marks = await read_data_marks("plasmodb", [spec])
    [carrier] = fold_option_criteria(spec).spec.criteria

    assert marks.run_on(carrier) == "genelist"
