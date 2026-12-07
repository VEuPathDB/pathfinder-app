"""The catalog tools: what search returns and what describe tells the model."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.eda import EdaPermissionEntry, EdaStudyDetail
from veupathdb.wdk.vdi.client import VdiServiceError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.facts_reads import read_sources
from strategist.ai.tools.standalone import _eda_open, eda_catalog
from strategist.ai.tools.standalone._eda_models import (
    EdaStudyDescription,
    EdaStudySearchResult,
)
from strategist.domain.reply_note import render_note
from strategist.domain.turn_facts import TurnFacts
from strategist.services.eda import private_datasets, study_site
from strategist.services.eda.catalog import (
    NAME_MATCH_GUIDANCE,
    StudyCard,
    StudySearch,
    UnknownEdaDatasetError,
)
from strategist.services.record_pages import record_page_url
from strategist.tests._support.eda_doubles import (
    no_gene_study,
    permission_entry,
    phenotype_study,
    study_of,
)
from strategist.tests._support.eda_wire import (
    PHENOTYPE_DATASET,
    PHENOTYPE_ENTITY,
    PHENOTYPE_STUDY,
)
from strategist.tests._support.recorded_vdi import no_own_datasets
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import summary_of

StudyResolver = Any


async def _wide_vocabulary_study(
    _site: str, _dataset_id: str
) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
    wide = {
        "id": "VAR_wide",
        "type": "string",
        "displayName": "Sample id",
        "dataShape": "categorical",
        "isMultiValued": False,
        "vocabulary": [f"term-{index}" for index in range(500)],
    }
    return permission_entry(), study_of([wide], entity_id="E")


async def _multifilter_study(
    _site: str, _dataset_id: str
) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
    category = {
        "id": "VAR_category",
        "type": "category",
        "displayName": "Assay results",
        "displayType": "multifilter",
    }
    children = [
        {
            "id": f"VAR_child_{index}",
            "type": "string",
            "displayName": f"Child {index}",
            "parentId": "VAR_category",
            "dataShape": "categorical",
            "vocabulary": ["yes", "no"],
        }
        for index in range(2)
    ]
    return permission_entry(), study_of(
        [category, *children], entity_id="EUPATH_0000096"
    )


async def _hidden_everywhere_study(
    _site: str, _dataset_id: str
) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
    hidden = {
        "id": "VAR_hidden",
        "type": "string",
        "displayName": "Internal batch",
        "dataShape": "categorical",
        "vocabulary": ["batch-1", "batch-2"],
        "hideFrom": ["everywhere"],
    }
    return permission_entry(), study_of([hidden], entity_id=PHENOTYPE_ENTITY)


def _serve_study(monkeypatch: pytest.MonkeyPatch, resolver: StudyResolver) -> None:
    monkeypatch.setattr(_eda_open, "get_study_detail_for_dataset", resolver)


def _published_on(monkeypatch: pytest.MonkeyPatch, *sites: str) -> None:
    async def publishing(dataset_ids: list[str]) -> dict[str, list[str]]:
        return {dataset_id: list(sites) for dataset_id in dataset_ids}

    monkeypatch.setattr(study_site, "sites_publishing", publishing)


@pytest.fixture(autouse=True)
def published_on_plasmodb(monkeypatch: pytest.MonkeyPatch) -> None:
    _published_on(monkeypatch, "plasmodb")


async def test_search_eda_studies_returns_cards_the_model_can_act_on(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    async def found(_site: str, _query: str, limit: int = 5) -> StudySearch:
        del limit
        return StudySearch(
            cards=[
                StudyCard(
                    dataset_id=PHENOTYPE_DATASET,
                    study_id=PHENOTYPE_STUDY,
                    display_name="Rodent malaria phenotypes",
                    short_display_name="Rod Mal Phenotype",
                    description="Phenotypes of genetically modified rodent malaria",
                    source_type="curated",
                    relevance=0.71,
                    can_subset=True,
                    can_export_rows=True,
                )
            ],
            catalog_size=120,
        )

    monkeypatch.setattr(eda_catalog, "search_studies", found)
    monkeypatch.setattr(eda_catalog, "own_dataset_cards", no_own_datasets)
    result = returned(
        await eda_catalog.search_eda_studies(lead_ctx, query="rodent malaria"),
        EdaStudySearchResult,
    )
    assert result.studies
    first = result.studies[0]
    assert first.dataset_id == PHENOTYPE_DATASET
    assert first.study_id == PHENOTYPE_STUDY
    assert first.can_export_rows is True
    assert "Phenotypes" in first.description
    assert "describe_eda_study" in result.guidance


async def test_search_eda_studies_says_so_when_nothing_matches(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    async def none(_site: str, _query: str, limit: int = 5) -> StudySearch:
        del limit
        return StudySearch(cards=[], catalog_size=0)

    monkeypatch.setattr(eda_catalog, "search_studies", none)
    monkeypatch.setattr(eda_catalog, "own_dataset_cards", no_own_datasets)
    result = returned(
        await eda_catalog.search_eda_studies(lead_ctx, query="nothing here"),
        EdaStudySearchResult,
    )
    assert result.studies == []
    assert "No EDA study" in result.guidance


async def test_search_eda_studies_carries_the_name_match_guidance(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """An unbuilt index degrades to a name match, and the model is told."""
    card = StudyCard(
        dataset_id="DS_heat",
        study_id="STUDY_heat",
        display_name="Heat shock response",
        short_display_name="",
        description="",
        source_type="curated",
    )

    async def by_name(_site: str, _query: str, limit: int = 5) -> StudySearch:
        del limit
        return StudySearch(cards=[card], catalog_size=87, ranking="name")

    monkeypatch.setattr(eda_catalog, "search_studies", by_name)
    monkeypatch.setattr(eda_catalog, "own_dataset_cards", no_own_datasets)
    result = returned(
        await eda_catalog.search_eda_studies(lead_ctx, query="gametocyte"),
        EdaStudySearchResult,
    )

    assert [study.dataset_id for study in result.studies] == ["DS_heat"]
    assert result.guidance.startswith(NAME_MATCH_GUIDANCE)


async def test_search_eda_studies_says_an_absent_study_is_not_on_the_site(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """A semantic top-k is the closest of the catalog, not a match on a name."""
    card = StudyCard(
        dataset_id="DS_hemocyte",
        study_id="STUDY_hemocyte",
        display_name="Hemocyte RNA-Seq after infection",
        short_display_name="",
        description="",
        source_type="curated",
        relevance=0.72,
    )

    async def closest(_site: str, _query: str, limit: int = 5) -> StudySearch:
        del limit
        return StudySearch(cards=[card, card, card], catalog_size=120)

    monkeypatch.setattr(eda_catalog, "search_studies", closest)
    monkeypatch.setattr(eda_catalog, "own_dataset_cards", no_own_datasets)
    result = returned(
        await eda_catalog.search_eda_studies(
            lead_ctx, query="Pinto hemocyte microarray"
        ),
        EdaStudySearchResult,
    )

    assert "catalog of 120" in result.guidance
    assert "is not on this site" in result.guidance
    assert "matched" not in result.guidance


async def test_describe_eda_study_reports_the_entity_tree_and_the_gene_entity(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, phenotype_study)
    result = returned(
        await eda_catalog.describe_eda_study(lead_ctx, dataset_id=PHENOTYPE_DATASET),
        EdaStudyDescription,
    )
    assert result.study_id == PHENOTYPE_STUDY
    assert result.gene_entity_id == PHENOTYPE_ENTITY
    entities = {e.entity_id: e for e in result.entities}
    assert PHENOTYPE_ENTITY in entities
    assert entities[PHENOTYPE_ENTITY].variable_count > 0
    assert entities[PHENOTYPE_ENTITY].has_gene_id is True
    assert result.variables == []


async def test_describe_eda_study_summarises_a_vocabulary_without_dumping_it(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """A tool payload must fit a context window; 4000 terms must not travel."""
    _serve_study(monkeypatch, phenotype_study)
    result = returned(
        await eda_catalog.describe_eda_study(
            lead_ctx, dataset_id=PHENOTYPE_DATASET, entity_id=PHENOTYPE_ENTITY
        ),
        EdaStudyDescription,
    )
    species = next(v for v in result.variables if v.variable_id == "VAR_035294d0")
    assert species.vocabulary_total == 3
    assert species.vocabulary == ["P. berghei", "P. falciparum", "P. yoelii"]
    assert species.is_multi_valued is True
    assert species.filter_type == "stringSet"
    assert species.entity_id == PHENOTYPE_ENTITY


async def test_describe_eda_study_lists_a_variable_the_site_hides_everywhere(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """hideFrom is UI advice, not access control; the variable is still filterable."""
    _serve_study(monkeypatch, _hidden_everywhere_study)
    result = returned(
        await eda_catalog.describe_eda_study(
            lead_ctx, dataset_id=PHENOTYPE_DATASET, entity_id=PHENOTYPE_ENTITY
        ),
        EdaStudyDescription,
    )
    hidden = next(v for v in result.variables if v.variable_id == "VAR_hidden")
    assert hidden.filter_type == "stringSet"
    assert hidden.vocabulary == ["batch-1", "batch-2"]


async def test_describe_eda_study_truncates_a_long_vocabulary_and_says_so(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, _wide_vocabulary_study)
    result = returned(
        await eda_catalog.describe_eda_study(
            lead_ctx, dataset_id=PHENOTYPE_DATASET, entity_id="E"
        ),
        EdaStudyDescription,
    )
    wide = result.variables[0]
    assert wide.vocabulary_total == 500
    assert len(wide.vocabulary) == 40
    assert wide.vocabulary_note is not None
    assert "500" in wide.vocabulary_note


async def test_describe_eda_study_names_a_multifilter_category_and_its_children(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, _multifilter_study)
    result = returned(
        await eda_catalog.describe_eda_study(
            lead_ctx, dataset_id=PHENOTYPE_DATASET, entity_id="EUPATH_0000096"
        ),
        EdaStudyDescription,
    )
    category = next(v for v in result.variables if v.filter_type == "multiFilter")
    assert category.sub_filter_variable_ids == ["VAR_child_0", "VAR_child_1"]
    assert category.vocabulary == []


async def test_describe_eda_study_refuses_a_study_with_no_gene_id_variable(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, no_gene_study)
    result = returned(
        await eda_catalog.describe_eda_study(lead_ctx, dataset_id=PHENOTYPE_DATASET),
        EdaStudyDescription,
    )
    assert result.gene_entity_id is None
    assert result.gene_entity_problem is not None
    assert "VEUPATHDB_GENE_ID" in result.gene_entity_problem


async def test_an_unknown_dataset_id_raises_a_model_retry_naming_the_tool(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    async def raises(
        _site: str, _dataset_id: str
    ) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
        unknown = "DS_nope"
        raise UnknownEdaDatasetError(unknown, ["DS_a", "DS_b"])

    _serve_study(monkeypatch, raises)
    with pytest.raises(ModelRetry) as excinfo:
        await eda_catalog.describe_eda_study(lead_ctx, dataset_id="DS_nope")
    assert "DS_nope" in str(excinfo.value)
    assert "search_eda_studies" in str(excinfo.value)


async def test_a_study_search_says_the_researchers_datasets_were_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def none(_site: str, _query: str, limit: int = 5) -> StudySearch:
        del limit
        return StudySearch(cards=[], catalog_size=0)

    async def vdi_down(*_args: object) -> object:
        msg = "VDI answered 503"
        raise VdiServiceError(msg, status=503)

    monkeypatch.setattr(eda_catalog, "search_studies", none)
    monkeypatch.setattr(private_datasets, "own_datasets", vdi_down)

    answered = await eda_catalog.search_eda_studies(
        lead_run_context(tool_call_id="call_1"), query="heat shock"
    )

    result = returned(answered, EdaStudySearchResult)
    unread = (
        "your own datasets were not read: External service error: VEuPathDB user "
        "datasets: VDI answered 503"
    )
    assert result.guidance.endswith(f" Y{unread[1:]}.")
    chunk = summary_of(answered)
    assert (chunk.data["action"], chunk.data["result"], chunk.data["status"]) == (
        "Looked up studies for heat shock",
        "No study matched; your own datasets were not read",
        "warn",
    )


def _cited(lead_ctx: RunContext[LeadDeps], note: str) -> tuple[TurnFacts, str]:
    facts = TurnFacts(sources=read_sources(lead_ctx.deps.turn_markers, [], None))
    return facts, render_note(note, facts)


async def test_a_study_the_turn_described_is_a_record_the_reply_links(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, phenotype_study)
    await eda_catalog.describe_eda_study(lead_ctx, dataset_id=PHENOTYPE_DATASET)

    facts, rendered = _cited(lead_ctx, f"The study [record:{PHENOTYPE_DATASET}].")

    page = record_page_url("plasmodb", "dataset", PHENOTYPE_DATASET)
    assert [(s.record_id, s.url, s.product) for s in facts.citable_records()] == [
        (PHENOTYPE_DATASET, page, "Rodent malaria phenotypes")
    ]
    assert page.endswith(f"/app/record/dataset/{PHENOTYPE_DATASET}")
    assert rendered == f"The study [{PHENOTYPE_DATASET}]({page})."


async def test_a_study_another_site_publishes_is_cited_on_that_site(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, phenotype_study)
    _published_on(monkeypatch, "vectorbase")
    await eda_catalog.describe_eda_study(lead_ctx, dataset_id="DS_89c1f6f48a")

    facts, _rendered = _cited(lead_ctx, "The study [record:DS_89c1f6f48a].")

    assert [(s.record_id, s.url) for s in facts.citable_records()] == [
        ("DS_89c1f6f48a", record_page_url("vectorbase", "dataset", "DS_89c1f6f48a"))
    ]
    assert "vectorbase" in facts.citable_records()[0].url


async def test_a_researchers_own_study_has_no_dataset_page_to_cite(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    async def own_study(
        site_id: str, dataset_id: str
    ) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
        entry, study = await phenotype_study(site_id, dataset_id)
        return entry.model_copy(update={"is_user_study": True}), study

    _serve_study(monkeypatch, own_study)
    await eda_catalog.describe_eda_study(lead_ctx, dataset_id="EDAUD_1")

    facts, rendered = _cited(lead_ctx, "The study [record:EDAUD_1].")

    assert (facts.citable_records(), rendered) == ([], "The study EDAUD_1.")
