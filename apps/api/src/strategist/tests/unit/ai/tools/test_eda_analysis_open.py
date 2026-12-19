"""open_study_analysis creates the analysis, binds the thread and cards the state."""

from __future__ import annotations

import json
from dataclasses import replace

import httpx
import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.eda import EdaClient, EdaPermissionEntry, EdaStudyDetail
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import SearchInspection, SearchOverviewResult

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import catalog_reads
from strategist.ai.tools.standalone import (
    _eda_open,
    catalog_discovery,
    eda_analysis,
    eda_catalog,
)
from strategist.ai.tools.standalone._eda_models import (
    EdaAnalysisOpened,
    EdaStudyDescription,
)
from strategist.services.eda import authoring, binding, catalog, study_site
from strategist.services.eda.catalog import UnknownEdaDatasetError
from strategist.services.record_pages import record_page_url
from strategist.tests._support.eda_doubles import (
    ANALYSIS_ID,
    RevisionCounter,
    no_gene_study,
    phenotype_study,
    read_analysis_detail,
    recorded_entity_counts,
)
from strategist.tests._support.eda_wire import (
    PHENOTYPE_DATASET,
    PHENOTYPE_ENTITY,
    PHENOTYPE_STUDY,
    fixture,
    wire_eda_client,
)
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import summary_of


@pytest.fixture(autouse=True)
def revisions(monkeypatch: pytest.MonkeyPatch) -> RevisionCounter:
    counter = RevisionCounter()
    monkeypatch.setattr(binding, "bump_analysis_revision", counter.bump)
    return counter


@pytest.fixture(autouse=True)
def published_on_plasmodb(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every study here is one plasmodb publishes, so the bind opens it."""

    async def publishing(dataset_ids: list[str]) -> dict[str, list[str]]:
        return {dataset_id: ["plasmodb"] for dataset_id in dataset_ids}

    monkeypatch.setattr(study_site, "sites_publishing", publishing)


@pytest.fixture(autouse=True)
def entity_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tools are read through their chunks, not through the count wire."""
    monkeypatch.setattr(binding, "subset_entity_counts", recorded_entity_counts)


async def _noop_bind(**_kwargs: object) -> None:
    return None


async def _resolved(value: str) -> str:
    return value


async def _fake_user_id(_site_id: str) -> str:
    return "1216062453"


def _serve_study(monkeypatch: pytest.MonkeyPatch, resolver: object) -> None:
    monkeypatch.setattr(_eda_open, "get_study_detail_for_dataset", resolver)
    monkeypatch.setattr(binding, "get_study_detail_for_dataset", resolver)


async def test_open_eda_analysis_creates_the_analysis_and_binds_the_conversation(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    bound: list[tuple[str, str, str]] = []

    async def open_it(_site: str, *, dataset_id: str, display_name: str) -> str:
        assert display_name
        assert dataset_id == PHENOTYPE_DATASET
        return ANALYSIS_ID

    async def bind(**kwargs: object) -> None:
        bound.append(
            (
                str(kwargs["dataset_id"]),
                str(kwargs["analysis_id"]),
                str(kwargs["site_id"]),
            )
        )

    monkeypatch.setattr(binding, "open_analysis", open_it)
    monkeypatch.setattr(binding, "bind_conversation_analysis", bind)
    monkeypatch.setattr(binding, "read_analysis", read_analysis_detail)
    _serve_study(monkeypatch, phenotype_study)

    answer = await eda_analysis.open_study_analysis(
        lead_ctx, dataset_id=PHENOTYPE_DATASET, purpose="keep the P. berghei rows"
    )
    result = returned(answer, EdaAnalysisOpened)
    assert result.analysis_id == ANALYSIS_ID
    assert result.study_id == PHENOTYPE_STUDY
    assert result.gene_entity_id == PHENOTYPE_ENTITY
    assert bound == [(PHENOTYPE_DATASET, ANALYSIS_ID, "plasmodb")]
    kinds = [chunk.type for chunk in answer.metadata]
    assert kinds == ["data-eda.analysis-state"]
    assert answer.metadata[0].data["revision"] == 1
    assert [
        (read.record_id, read.url)
        for read in lead_ctx.deps.turn_markers.records_retrieved
    ] == [
        (PHENOTYPE_DATASET, record_page_url("plasmodb", "dataset", PHENOTYPE_DATASET))
    ]


async def test_open_study_analysis_summary_uses_full_study_title(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    async def open_it(_site: str, *, dataset_id: str, display_name: str) -> str:
        del dataset_id, display_name
        return ANALYSIS_ID

    async def noop_bind(**_kwargs: object) -> None:
        return None

    monkeypatch.setattr(binding, "open_analysis", open_it)
    monkeypatch.setattr(binding, "bind_conversation_analysis", noop_bind)
    monkeypatch.setattr(binding, "read_analysis", read_analysis_detail)
    _serve_study(monkeypatch, phenotype_study)

    ctx = replace(lead_ctx, tool_call_id="call-open-1")
    answer = await eda_analysis.open_study_analysis(
        ctx,
        dataset_id=PHENOTYPE_DATASET,
        purpose="Short label trimmed at fifty chars on the server",
    )
    assert (
        summary_of(answer).data["action"]
        == "Opened the study Rodent malaria phenotypes"
    )


async def test_open_eda_analysis_cuts_a_long_purpose_before_the_wire(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """The user service refuses a displayName over 50 UTF-8 bytes."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/permissions"):
            return httpx.Response(200, json=fixture("permissions"))
        if "/analyses/" in request.url.path and request.method == "POST":
            return httpx.Response(200, json={"analysisId": ANALYSIS_ID})
        return httpx.Response(404, json={"status": "not-found"})

    client = EdaClient(
        base_url="https://qa.plasmodb.org/eda", transport=httpx.MockTransport(handler)
    )
    monkeypatch.setattr(catalog, "get_eda_client", lambda _s: client)
    monkeypatch.setattr(authoring, "get_eda_client", lambda _s: client)
    wire_eda_client(monkeypatch, client)
    monkeypatch.setattr(authoring, "resolve_eda_user_id", _fake_user_id)
    monkeypatch.setattr(binding, "bind_conversation_analysis", _noop_bind)
    monkeypatch.setattr(binding, "read_analysis", read_analysis_detail)
    _serve_study(monkeypatch, phenotype_study)

    purpose = (
        "Febrile versus normal differential expression in the LRR5 and DHC "
        "heat-shock RNA-seq study"
    )
    assert len(purpose) == 90
    token = veupathdb_auth_token_ctx.set("t")
    try:
        answer = await eda_analysis.open_study_analysis(
            lead_ctx, dataset_id="DS_16bc228c8e", purpose=purpose
        )
    finally:
        veupathdb_auth_token_ctx.reset(token)
        await client.close()

    result = returned(answer, EdaAnalysisOpened)
    assert result.analysis_id == ANALYSIS_ID
    posts = [r for r in seen if r.method == "POST" and "/analyses/" in r.url.path]
    sent = json.loads(posts[0].content)["displayName"]
    assert sent == "Febrile versus normal differential expression in t"
    assert len(sent.encode()) == 50


async def test_opening_a_second_analysis_replaces_the_binding(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """One conversation binds at most one open analysis at a time."""
    calls: list[str] = []

    async def bind(**kwargs: object) -> None:
        calls.append(str(kwargs["analysis_id"]))

    monkeypatch.setattr(binding, "bind_conversation_analysis", bind)
    monkeypatch.setattr(binding, "open_analysis", lambda *_a, **_k: _resolved("A"))
    monkeypatch.setattr(binding, "read_analysis", read_analysis_detail)
    _serve_study(monkeypatch, phenotype_study)
    await eda_analysis.open_study_analysis(
        lead_ctx, dataset_id=PHENOTYPE_DATASET, purpose="first"
    )
    monkeypatch.setattr(binding, "open_analysis", lambda *_a, **_k: _resolved("B"))
    await eda_analysis.open_study_analysis(
        lead_ctx, dataset_id=PHENOTYPE_DATASET, purpose="second"
    )
    assert calls == ["A", "B"]


async def test_opening_an_analysis_on_a_study_with_no_gene_id_warns_the_model(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """A study with no gene column can be explored and cannot be exported."""
    monkeypatch.setattr(binding, "open_analysis", lambda *_a, **_k: _resolved("A"))
    monkeypatch.setattr(binding, "read_analysis", read_analysis_detail)
    monkeypatch.setattr(binding, "bind_conversation_analysis", _noop_bind)
    _serve_study(monkeypatch, no_gene_study)

    answer = await eda_analysis.open_study_analysis(
        lead_ctx, dataset_id=PHENOTYPE_DATASET, purpose="explore"
    )
    result = returned(answer, EdaAnalysisOpened)
    assert "cannot export" in result.guidance
    assert result.can_export_rows is False


async def test_opening_an_analysis_on_an_unknown_dataset_creates_nothing(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """The study resolves first, so a bad id never leaves an orphan analysis."""
    opened: list[str] = []

    async def raises(
        _site: str, _dataset_id: str
    ) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
        unknown = "DS_nope"
        raise UnknownEdaDatasetError(unknown, ["DS_a"])

    async def open_it(_site: str, **_kwargs: object) -> str:
        opened.append("opened")
        return "A"

    monkeypatch.setattr(_eda_open, "get_study_detail_for_dataset", raises)
    monkeypatch.setattr(binding, "open_analysis", open_it)
    monkeypatch.setattr(binding, "bind_conversation_analysis", _noop_bind)
    with pytest.raises(ModelRetry) as excinfo:
        await eda_analysis.open_study_analysis(
            lead_ctx, dataset_id="DS_nope", purpose="explore"
        )
    assert "search_studies" in str(excinfo.value)
    assert opened == []


def test_open_eda_analysis_mentions_pca_discovery() -> None:
    doc = eda_analysis.open_study_analysis.__doc__ or ""
    assert "PCA" in doc


async def test_describe_eda_study_guides_opening_before_filtering(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _serve_study(monkeypatch, phenotype_study)

    answer = await eda_catalog.describe_study(
        lead_ctx, dataset_id=PHENOTYPE_DATASET, entity_id=PHENOTYPE_ENTITY
    )
    result = returned(answer, EdaStudyDescription)
    assert "open_study_analysis" in result.guidance
    assert "set_study_filters" in result.guidance
    assert "export_study_subset" in result.guidance
    assert "export_de_genes" in result.guidance


async def test_get_search_overview_appends_eda_unlock_and_combine_guidance(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    def _inspection(search_name: str, eda_guidance: str) -> SearchInspection:
        return SearchInspection(
            record_type="transcript",
            definition=WDKSearch(url_segment=search_name),
            overview=SearchOverviewResult(
                search_name=search_name,
                display_name=search_name,
                description="Filter genes.",
                record_type="transcript",
                eda_guidance=eda_guidance,
            ),
        )

    async def _inspect(
        _site_id: str,
        search_name: str,
        **_kwargs: object,
    ) -> SearchInspection:
        guidance = "This search is EDA-backed." if "EdaSubset" in search_name else ""
        return _inspection(search_name, guidance)

    monkeypatch.setattr(catalog_discovery, "inspect_search", _inspect)
    eda_returned = await catalog_reads.get_search_overview(
        lead_ctx,
        search_names=["GenesByPhenotypeEdaSubset_PlasmoDB_RSRC", "GenesByGoTerm"],
    )
    batch = returned(eda_returned, catalog_discovery.SearchOverviewBatchResult)
    eda_overview = batch.searches[0].overview
    plain_overview = batch.searches[1].overview
    assert eda_overview is not None
    assert plain_overview is not None
    assert eda_overview.eda_guidance == (
        "This search is EDA-backed. "
        "Call search_studies and describe_study to locate the study and its "
        "variables, then call open_study_analysis to unlock read_study_filter_sheet, "
        "set_study_filters, preview_study_subset, run_study_comparison, run_study_pca, "
        "export_study_subset, and export_de_genes (once a comparison completes). "
        "Exported steps are ordinary WDK steps combinable via "
        "placement={'kind': 'beside_root', 'operator': ...} or combine_drafts."
    )
    assert plain_overview.eda_guidance == ""
