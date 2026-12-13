from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelRetry
from veupathdb.eda import (
    EdaAnalysisDescriptor,
    EdaAnalysisDetail,
    EdaDistributionResponse,
    EdaFilter,
    EdaNumberRangeFilter,
    EdaPermissionEntry,
    EdaStringSetFilter,
    EdaStudyDetail,
    EdaSubsetDescriptor,
)

from strategist.ai.lead.recorded_cards import the_card_asked
from strategist.ai.tools.standalone import _eda_step_cut, eda_step
from strategist.ai.tools.standalone._eda_step_guard import UnstatedCut, subset_basis
from strategist.domain.strategy.analysis_binding import SubsetBasis
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.eda import cut_offer
from strategist.services.eda.authoring import SubsetPreview
from strategist.services.eda.steps import EdaStepPlan
from strategist.services.strategies.commit import CommitResult
from strategist.tests._support.eda_doubles import (
    ANALYSIS_ID,
    permission_entry,
    study_of,
)
from strategist.tests._support.eda_step_doubles import (
    recording_commit,
    wire_analysis,
    wire_gene_count,
)
from strategist.tests._support.eda_wire import PHENOTYPE_DATASET, PHENOTYPE_ENTITY
from strategist.tests._support.run_context import lead_run_context

_ESSENTIAL_ANYWHERE = (
    "I want a list of apicomplexan genes that are essential in any experiment "
    "from any apicomplexan organism"
)
_MUTABILITY = "VAR_47355ec9"
_MIS_PLUS_RANK = "VAR_a16860c0"
_PHENOTYPE = "VAR_9febbd7f"


def _a1h1() -> EdaStudyDetail:
    variables: list[dict[str, Any]] = [
        {
            "id": "VEUPATHDB_GENE_ID",
            "type": "string",
            "displayName": "Gene",
            "dataShape": "categorical",
        },
        {
            "id": _MUTABILITY,
            "type": "string",
            "displayName": "Mutability in CDS",
            "dataShape": "categorical",
            "vocabulary": ["mutable", "nonmutable", "not determined"],
        },
        {
            "id": _MIS_PLUS_RANK,
            "type": "integer",
            "displayName": "MIS Plus Rank",
            "dataShape": "continuous",
            "definition": "Rank of MIS Plus",
            "distributionDefaults": {"rangeMin": 1, "rangeMax": 5408},
        },
    ]
    return study_of(variables, entity_id=PHENOTYPE_ENTITY)


def _berghei() -> EdaStudyDetail:
    variables: list[dict[str, Any]] = [
        {
            "id": _PHENOTYPE,
            "type": "string",
            "displayName": "Phenotype",
            "dataShape": "categorical",
            "vocabulary": [
                "Dispensable",
                "Essential",
                "Fast",
                "Insufficient data",
                "Slow",
            ],
        },
    ]
    return study_of(variables, entity_id=PHENOTYPE_ENTITY)


def _rank_top_100() -> EdaNumberRangeFilter:
    return EdaNumberRangeFilter(
        entity_id=PHENOTYPE_ENTITY, variable_id=_MIS_PLUS_RANK, min=1, max=100
    )


def _unstated(name: str, variable_id: str, at_most: float) -> UnstatedCut:
    low = "1.0" if variable_id == _MIS_PLUS_RANK else "-6.89"
    return UnstatedCut(
        shown=f"{name} is between {low} and {at_most:.1f}",
        entity_id=PHENOTYPE_ENTITY,
        variable_id=variable_id,
        variable_name=name,
        at_least=None,
        at_most=at_most,
    )


def test_an_unstated_rank_cut_is_held_for_the_card() -> None:
    assert subset_basis([_rank_top_100()], _a1h1()) == [
        _unstated("MIS Plus Rank", _MIS_PLUS_RANK, 100)
    ]


def test_a_class_the_study_declares_passes() -> None:
    essential = EdaStringSetFilter(
        entity_id=PHENOTYPE_ENTITY, variable_id=_PHENOTYPE, string_set=["Essential"]
    )

    assert subset_basis([essential], _berghei()) == [
        SubsetBasis(filter="Phenotype is one of Essential", basis="study")
    ]


async def _a1h1_reader(
    _site: str, _dataset_id: str
) -> tuple[EdaPermissionEntry, EdaStudyDetail]:
    return permission_entry(), _a1h1()


async def _a1h1_preview(
    _site: str,
    *,
    dataset_id: str,
    entity_id: str,
    filters: Sequence[EdaFilter],
    distribution_variable_id: str | None = None,
) -> SubsetPreview:
    assert (dataset_id, list(filters)) == (PHENOTYPE_DATASET, [])
    classes = {"mutable": 3120, "nonmutable": 1904, "not determined": 384}
    histogram = [
        {"value": n, "binStart": v, "binEnd": v, "binLabel": v}
        for v, n in classes.items()
    ]
    return SubsetPreview(
        entity_id=entity_id,
        entity_display_name=entity_id,
        entity_display_name_plural=entity_id,
        count=5408,
        unfiltered_count=5408,
        distribution=(
            EdaDistributionResponse.model_validate({"histogram": histogram})
            if distribution_variable_id == _MUTABILITY
            else None
        ),
    )


async def _no_commit(**kwargs: object) -> CommitResult:
    reason = f"no export may reach the commit: {sorted(kwargs)}"
    raise AssertionError(reason)


def _analysis(filters: list[EdaFilter]) -> EdaAnalysisDetail:
    return EdaAnalysisDetail(
        analysis_id=ANALYSIS_ID,
        display_name="A1H1 essential genes",
        study_id=PHENOTYPE_DATASET,
        num_filters=len(filters),
        num_computations=0,
        descriptor=EdaAnalysisDescriptor(
            subset=EdaSubsetDescriptor(descriptor=filters)
        ),
    )


async def test_create_eda_step_writes_no_unstated_cut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = StrategySession(site_id="plasmodb")
    session.add_graph(StrategyGraph("g1", "Essential genes", "plasmodb"))
    ctx = lead_run_context(user_prompt=_ESSENTIAL_ANYWHERE, strategy_session=session)
    wire_analysis(monkeypatch, _analysis([_rank_top_100()]))
    counted = wire_gene_count(monkeypatch, study=_a1h1_reader)
    monkeypatch.setattr(eda_step, "apply_operations_and_commit", _no_commit)
    monkeypatch.setattr(cut_offer, "preview_subset", _a1h1_preview)

    with pytest.raises(ModelRetry) as refusal:
        await eda_step.export_the_analysis(ctx)

    assert "consult_user" in str(refusal.value)
    [card] = the_card_asked([], ctx.deps.state.domain.open_questions)
    assert [o.label for o in card.options] == [
        "Mutability in CDS: mutable (3120 genes)",
        "Mutability in CDS: nonmutable (1904 genes)",
        "Mutability in CDS: not determined (384 genes)",
    ]
    graph = session.get_graph(None)
    assert graph is not None
    assert list(graph.steps) == []
    assert counted == []


def test_a_stated_numeric_cut_passes_as_stated_basis() -> None:
    [basis] = subset_basis(
        [_rank_top_100()],
        _a1h1(),
        messages=["Keep genes with MIS Plus Rank from 1 to 100."],
    )
    assert basis == SubsetBasis(
        filter="MIS Plus Rank is between 1.0 and 100.0",
        basis="stated",
    )


def test_digits_inside_an_identifier_do_not_state_a_cut() -> None:
    assert subset_basis(
        [_rank_top_100()],
        _a1h1(),
        messages=["Search DS_100 for essential genes."],
    ) == [_unstated("MIS Plus Rank", _MIS_PLUS_RANK, 100)]


async def test_create_eda_step_exports_a_stated_numeric_cut_without_asking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = StrategySession(site_id="plasmodb")
    session.add_graph(StrategyGraph("g1", "Essential genes", "plasmodb"))
    ctx = lead_run_context(
        user_prompt="Keep genes with MIS Plus Rank from 1 to 100.",
        strategy_session=session,
    )
    wire_analysis(monkeypatch, _analysis([_rank_top_100()]))
    wire_gene_count(monkeypatch, study=_a1h1_reader)
    applied: list[Any] = []

    async def _same_plan(_site: str, plan: EdaStepPlan) -> EdaStepPlan:
        return plan

    monkeypatch.setattr(
        eda_step, "apply_operations_and_commit", recording_commit(applied)
    )
    monkeypatch.setattr(_eda_step_cut, "on_the_sites_own_search", _same_plan)
    monkeypatch.setattr(cut_offer, "preview_subset", _a1h1_preview)

    await eda_step.export_the_analysis(ctx)

    assert len(applied) == 1
    assert the_card_asked([], ctx.deps.state.domain.open_questions) == []
