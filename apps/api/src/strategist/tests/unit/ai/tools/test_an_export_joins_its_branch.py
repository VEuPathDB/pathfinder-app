"""An export combined with the strategy joins its one root."""

from __future__ import annotations

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree
from veupathdb.eda import (
    EdaAnalysisDescriptor,
    EdaAnalysisDetail,
    EdaSubsetDescriptor,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _eda_step_cut, eda_step
from strategist.ai.tools.standalone._eda_step_arguments import BesideRoot
from strategist.ai.tools.standalone._eda_step_export import EdaStepCreated
from strategist.ai.tools.standalone._eda_step_write import ExportJoin
from strategist.domain.eda_thread import ConversationAnalysisView
from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.session import StrategyGraph
from strategist.services.eda.export import GeneBasis
from strategist.services.eda.steps import EdaStepPlan
from strategist.tests._support.eda_wire import PHENOTYPE_DATASET
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    install_stub_api,
    session_with,
)
from strategist.tests.unit.ai.tools.conftest import summary_of
from strategist.tests.unit.domain.strategy._builders import combine, leaf, shape


async def _bound(_ctx: object) -> ConversationAnalysisView:
    return ConversationAnalysisView(
        site_id="plasmodb",
        dataset_id=PHENOTYPE_DATASET,
        analysis_id="t4fszEJ",
        revision=1,
    )


async def _read(_site: str, *, analysis_id: str) -> EdaAnalysisDetail:
    return EdaAnalysisDetail(
        analysis_id=analysis_id,
        display_name="berghei subset",
        study_id=PHENOTYPE_DATASET,
        num_filters=0,
        descriptor=EdaAnalysisDescriptor(subset=EdaSubsetDescriptor(descriptor=[])),
    )


async def _the_whole_subset(
    binding: ConversationAnalysisView, *_cut: object, **_extra: object
) -> tuple[None, EdaStepPlan]:
    plan = EdaStepPlan(
        node=StrategyStepNode(search_name="GenesByEdaSubset"),
        is_compute_backed=False,
        binding=AnalysisBinding(
            dataset_id=binding.dataset_id, words="The genes of the analysis"
        ),
        basis=GeneBasis(dataset_id=binding.dataset_id, filters=[]),
    )
    return None, plan


def _thread(
    monkeypatch: pytest.MonkeyPatch, held: StrategyStepNode
) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        user_prompt="export the berghei subset",
        strategy_session=session_with(held, {}),
        tool_call_id="c1",
    )
    install_stub_api(monkeypatch)
    monkeypatch.setattr(_eda_step_cut, "open_analysis_of", _bound)
    monkeypatch.setattr(_eda_step_cut, "read_analysis", _read)
    monkeypatch.setattr(_eda_step_cut, "the_cut", _the_whole_subset)
    return ctx


def _graph(ctx: RunContext[LeadDeps]) -> StrategyGraph:
    graph = ctx.deps.runtime.strategy_session.graph
    assert graph is not None
    return graph


@pytest.mark.unrecorded_searches("geneById", "GenesByEdaSubset")
async def test_combine_with_root_joins_the_one_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held = combine("step_c1", leaf("step_k1"), leaf("step_k2"))
    ctx = _thread(monkeypatch, held)

    answer = await eda_step.export_the_analysis(
        ctx, placement=BesideRoot(kind="beside_root", operator=CombineOp.MINUS)
    )

    exported = returned(answer, EdaStepCreated)
    graph = _graph(ctx)
    assert shape(graph) == (f"((step_k1 INTERSECT step_k2) MINUS {exported.step_id})")
    assert exported.join == ExportJoin(
        combine_step_id=graph.primary_root_id() or "",
        operator=CombineOp.MINUS,
        joined_step_id="step_c1",
    )
    assert summary_of(answer).data["action"] == (
        "Combined a step from the study (MINUS)"
    )


async def test_combine_with_root_needs_one_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _thread(monkeypatch, leaf("step_k1"))
    graph = _graph(ctx)
    graph.steps.update(flatten_tree(leaf("step_loose")))
    graph.recompute_roots()

    with pytest.raises(ModelRetry) as raised:
        await eda_step.export_the_analysis(
            ctx, placement=BesideRoot(kind="beside_root", operator=CombineOp.INTERSECT)
        )

    assert "this strategy has 2: ['step_k1', 'step_loose']" in str(raised.value)
    assert sorted(graph.steps) == ["step_k1", "step_loose"]
