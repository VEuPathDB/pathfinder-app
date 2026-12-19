"""create_study_step chooses the search, writes the spec and attaches the step."""

from __future__ import annotations

import inspect
import json
from typing import Any

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree
from veupathdb.eda import EdaAnalysisDetail
from veupathdb.errors import ValidationError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import eda_step
from strategist.ai.tools.standalone._eda_step_arguments import IntoSlot
from strategist.ai.tools.standalone._eda_step_export import (
    EdaStepCreated,
)
from strategist.ai.tools.toolsets import eda
from strategist.domain.eda_parts import OpenEdaSheet, VolcanoCut
from strategist.domain.strategy.operations.apply import apply_operation
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.eda.gene_subset import GeneCount
from strategist.services.strategies.commit import CommitResult
from strategist.tests._support.eda_step_doubles import (
    PHENOTYPE_GENES,
    CountedSubset,
    de_analysis,
    phenotype_subset,
    pushing_commit,
    recording_commit,
    sample_filter,
    wire_analysis,
    wire_gene_count,
)
from strategist.tests._support.eda_wire import (
    PHENOTYPE_DATASET,
    PHENOTYPE_ENTITY,
    PHENOTYPE_STUDY,
)
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


@pytest.fixture
def lead_ctx() -> RunContext[LeadDeps]:
    session = StrategySession(site_id="plasmodb")
    session.add_graph(StrategyGraph("g1", "Test", "plasmodb"))
    return lead_run_context(
        user_prompt="export the febrile subset", strategy_session=session
    )


# A comparison of the RNA-Seq study's samples, which a compute export needs.
_COMPUTED = de_analysis(filters=[sample_filter()], with_computation=True)


def _wire(
    monkeypatch: pytest.MonkeyPatch,
    *,
    detail: EdaAnalysisDetail,
    commit: object | None = None,
    genes: GeneCount = PHENOTYPE_GENES,
) -> list[CountedSubset]:
    wire_analysis(monkeypatch, detail)
    counted = wire_gene_count(monkeypatch, genes=genes)
    if commit is not None:
        monkeypatch.setattr(eda_step, "apply_operations_and_commit", commit)
    return counted


async def test_a_subset_export_uses_the_studys_own_subset_search(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    applied: list[Any] = []
    _wire(monkeypatch, detail=phenotype_subset(), commit=recording_commit(applied))

    answer = await eda_step.export_the_analysis(lead_ctx)

    step = applied[0][0].step
    assert (
        step.search_name == "GenesByPhenotypeEdaSubset_PlasmoDB_Rod_Mal_Phenotype_RSRC"
    )
    assert step.parameters["eda_dataset_id"].value == PHENOTYPE_DATASET
    spec = json.loads(step.parameters["eda_analysis_spec"].value)
    assert spec["studyId"] == PHENOTYPE_DATASET
    assert spec["descriptor"]["subset"]["descriptor"][0]["stringSet"] == ["P. berghei"]
    assert step.display_name == "berghei subset"
    result = returned(answer, EdaStepCreated)
    assert (
        result.search_name
        == "GenesByPhenotypeEdaSubset_PlasmoDB_Rod_Mal_Phenotype_RSRC"
    )
    assert result.is_compute_backed is False
    assert result.step_id == step.id
    assert "330423363" in result.guidance


async def test_a_compute_export_uses_the_viz_with_compute_search(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    applied: list[Any] = []
    _wire(
        monkeypatch,
        detail=_COMPUTED,
        commit=recording_commit(applied),
    )

    answer = await eda_step.export_the_analysis(
        lead_ctx,
        volcano=VolcanoCut(effect_size_threshold=1.0, significance_threshold=0.05),
    )

    step = applied[0][0].step
    assert step.search_name == "GenesByEdaVizWithCompute"
    spec = json.loads(step.parameters["eda_analysis_spec"].value)
    viz = spec["descriptor"]["computations"][0]["visualizations"][0]["descriptor"]
    assert viz["configuration"]["effectSizeThreshold"] == 1.0
    assert viz["configuration"]["significanceThreshold"] == 0.05
    assert viz["configuration"]["effectDirection"] == "upAndDown"
    result = returned(answer, EdaStepCreated)
    assert result.search_name == "GenesByEdaVizWithCompute"
    assert result.is_compute_backed is True


def test_the_export_takes_no_search_name() -> None:
    """The export writes the generic search of its kind and no other."""
    assert (
        "search_name" not in inspect.signature(eda_step.export_the_analysis).parameters
    )


@pytest.mark.parametrize(
    ("detail", "significance", "search"),
    [
        (_COMPUTED, 0.05, "GenesByEdaVizWithCompute"),
        (
            phenotype_subset(),
            None,
            "GenesByPhenotypeEdaSubset_PlasmoDB_Rod_Mal_Phenotype_RSRC",
        ),
    ],
    ids=["a cut writes the compute search", "no cut writes the subset search"],
)
async def test_the_export_writes_the_search_its_cut_decides(
    monkeypatch: pytest.MonkeyPatch,
    lead_ctx: RunContext[LeadDeps],
    detail: EdaAnalysisDetail,
    significance: float | None,
    search: str,
) -> None:
    applied: list[Any] = []
    _wire(monkeypatch, detail=detail, commit=recording_commit(applied))

    await eda_step.export_the_analysis(
        lead_ctx,
        volcano=(
            None
            if significance is None
            else VolcanoCut(
                effect_size_threshold=1.0, significance_threshold=significance
            )
        ),
    )

    assert [op.step.search_name for op in applied[0]] == [search]


async def test_the_thresholds_are_written_into_the_analysis_not_into_a_parameter(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """The thresholds a user drags ARE the search parameters; they ride in the JSON."""
    applied: list[Any] = []
    _wire(
        monkeypatch,
        detail=_COMPUTED,
        commit=recording_commit(applied),
    )

    await eda_step.export_the_analysis(
        lead_ctx,
        volcano=VolcanoCut(effect_size_threshold=2.0, significance_threshold=0.01),
    )

    step = applied[0][0].step
    assert set(step.parameters) == {"eda_dataset_id", "eda_analysis_spec"}


async def test_attaching_into_a_slot_builds_the_slot_attach_point(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    applied: list[Any] = []
    _wire(monkeypatch, detail=phenotype_subset(), commit=recording_commit(applied))
    graph = lead_ctx.deps.runtime.strategy_session.graph
    assert graph is not None
    graph.steps.update(
        flatten_tree(StrategyStepNode(id="s1", search_name="GenesByTaxon"))
    )

    await eda_step.export_the_analysis(
        lead_ctx,
        placement=IntoSlot(kind="into_slot", attach_to_step_id="s1", slot="secondary"),
    )

    attach = applied[0][0].attach
    assert attach.mode == "into-slot"
    assert attach.target_step_id == "s1"
    assert attach.slot == "secondary"


async def test_a_step_with_no_attach_point_becomes_a_new_root(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    applied: list[Any] = []
    _wire(monkeypatch, detail=phenotype_subset(), commit=recording_commit(applied))

    await eda_step.export_the_analysis(lead_ctx)

    assert applied[0][0].attach.mode == "new-root"


async def test_a_compute_export_with_no_computation_names_the_compute_tool(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    _wire(monkeypatch, detail=phenotype_subset())

    with pytest.raises(ModelRetry) as excinfo:
        await eda_step.export_the_analysis(
            lead_ctx,
            volcano=VolcanoCut(effect_size_threshold=1.0, significance_threshold=0.05),
        )

    assert "run_study_comparison" in str(excinfo.value)


async def test_a_session_with_no_graph_fails_loudly(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """A turn always hydrates a graph, so its absence is a wiring fault."""
    _wire(monkeypatch, detail=phenotype_subset())
    lead_ctx.deps.runtime.strategy_session.graph = None

    with pytest.raises(ValidationError) as excinfo:
        await eda_step.export_the_analysis(lead_ctx)

    assert excinfo.value.title == "No active strategy"
    assert excinfo.value.detail == (
        "The conversation holds no strategy to add the step to."
    )


async def _export_through_the_toolset(ctx: RunContext[LeadDeps]) -> None:
    if (
        ctx.deps.state.domain.open_eda_sheet is None
        and ctx.deps.state.domain.eda_analysis is None
    ):
        ctx.deps.state.domain.open_eda_sheet = OpenEdaSheet(dataset_id="DS_x")
    toolset = eda.build_toolset()
    tool = (await toolset.get_tools(ctx))["export_study_subset"]
    await toolset.call_tool("export_study_subset", {}, ctx, tool)


async def test_an_export_the_site_did_not_take_still_marks_the_turn(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """A detached export changed the canvas, so the turn wrote to the strategy."""

    graph = lead_ctx.deps.runtime.strategy_session.get_graph(None)
    assert graph is not None

    async def unsynced_commit(*, deps: object, ops: list[Any]) -> CommitResult:
        del deps
        apply_operation(graph, ops[0])
        return CommitResult(description="added a step")

    _wire(monkeypatch, detail=phenotype_subset(), commit=unsynced_commit)

    await _export_through_the_toolset(lead_ctx)

    markers = lead_ctx.deps.state.turn_markers
    assert markers.edited is True
    assert markers.changed_strategy is True


async def test_an_export_the_site_took_records_the_build(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    applied: list[Any] = []
    _wire(
        monkeypatch,
        detail=phenotype_subset(),
        commit=pushing_commit(
            applied, session=lead_ctx.deps.runtime.strategy_session, count=132
        ),
    )

    await _export_through_the_toolset(lead_ctx)

    markers = lead_ctx.deps.state.turn_markers
    assert (markers.edited, markers.strategy_writes) == (True, 1)


async def test_a_subset_that_selects_no_genes_is_not_exported(
    monkeypatch: pytest.MonkeyPatch, lead_ctx: RunContext[LeadDeps]
) -> None:
    """A sample-level filter selects samples; the step it would make holds no gene."""
    committed: list[object] = []

    async def commit(**kwargs: object) -> CommitResult:
        committed.append(kwargs)
        reason = "no export may reach the commit"
        raise AssertionError(reason)

    counted = _wire(
        monkeypatch,
        detail=phenotype_subset(),
        commit=commit,
        genes=GeneCount(count=0, unfiltered_count=PHENOTYPE_GENES.unfiltered_count),
    )

    with pytest.raises(ModelRetry) as refusal:
        await eda_step.export_the_analysis(lead_ctx)

    whole = PHENOTYPE_GENES.unfiltered_count
    assert f"0 of the {whole:,} genes on Gene Phenotype Data" in str(refusal.value)
    assert "run_study_comparison" in str(refusal.value)
    assert committed == []
    assert [(c.study_id, c.entity_id) for c in counted] == [
        (PHENOTYPE_STUDY, PHENOTYPE_ENTITY),
    ]
    assert list(counted[0].filters) == phenotype_subset().descriptor.subset.descriptor
