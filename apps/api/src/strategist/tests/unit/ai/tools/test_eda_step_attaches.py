"""Where ``create_study_step`` puts the exported step in the strategy."""

from __future__ import annotations

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyStepNode,
    flatten_tree,
)

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _eda_step_cut, eda_step
from strategist.ai.tools.standalone._eda_step_arguments import BesideRoot, IntoSlot
from strategist.ai.tools.standalone._eda_step_export import EdaStepCreated
from strategist.ai.tools.standalone._eda_step_write import ExportJoin
from strategist.domain.strategy.session import StrategyGraph
from strategist.tests._support.eda_step_doubles import (
    bound,
    read_detail,
    wire_gene_count,
)
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    combine,
    install_stub_api,
    leaf,
    session_with,
)
from strategist.tests.unit.ai.tools.conftest import summary_of


def _wire(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_eda_step_cut, "open_analysis_of", bound)
    monkeypatch.setattr(_eda_step_cut, "read_analysis", read_detail)
    wire_gene_count(monkeypatch)


def _lead_ctx_over(root: StrategyStepNode) -> RunContext[LeadDeps]:
    return lead_run_context(
        user_prompt="export the berghei subset",
        strategy_session=session_with(root, {}),
        tool_call_id="call_export",
    )


def _graph(ctx: RunContext[LeadDeps]) -> StrategyGraph:
    graph = ctx.deps.runtime.strategy_session.graph
    assert graph is not None
    return graph


@pytest.mark.unrecorded_searches("__combine__")
async def test_an_export_into_a_free_slot_takes_that_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stub_api(monkeypatch)
    ctx = _lead_ctx_over(
        StrategyStepNode(
            id="step_c1",
            search_name=COMBINE_SEARCH_NAME,
            operator=CombineOp.INTERSECT,
            primary_input=leaf("step_k1"),
        ),
    )
    _wire(monkeypatch)

    answer = await eda_step.export_the_analysis(
        ctx,
        placement=IntoSlot(
            kind="into_slot", attach_to_step_id="step_c1", slot="secondary"
        ),
    )

    exported = returned(answer, EdaStepCreated).step_id
    joined = _graph(ctx).steps["step_c1"]
    assert (joined.primary_input_id, joined.secondary_input_id) == (
        "step_k1",
        exported,
    )
    assert _graph(ctx).roots == {"step_c1"}


async def test_an_export_beside_the_strategy_stands_as_a_second_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stub_api(monkeypatch)
    ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))
    _wire(monkeypatch)

    answer = await eda_step.export_the_analysis(ctx)

    exported = returned(answer, EdaStepCreated).step_id
    assert _graph(ctx).roots == {"step_c1", exported}


class TestCombiningTheExportWithTheRoot:
    """The gesture WDK calls "add step": combine the export with the result."""

    def _ctx(self) -> RunContext[LeadDeps]:
        return _lead_ctx_over(leaf("step_k1"))

    async def test_the_export_becomes_the_second_input_of_a_new_root(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        install_stub_api(monkeypatch)
        ctx = self._ctx()
        _wire(monkeypatch)

        answer = await eda_step.export_the_analysis(
            ctx, placement=BesideRoot(kind="beside_root", operator=CombineOp.INTERSECT)
        )

        exported = returned(answer, EdaStepCreated).step_id
        graph = _graph(ctx)
        root_id = graph.primary_root_id()
        assert root_id is not None
        root = graph.steps[root_id]
        assert root.operator is CombineOp.INTERSECT
        assert root.primary_input_id == "step_k1"
        assert root.secondary_input_id == exported
        assert sorted(graph.steps) == sorted([root_id, "step_k1", exported])

    async def test_the_result_and_the_summary_name_the_join(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        install_stub_api(monkeypatch)
        ctx = self._ctx()
        _wire(monkeypatch)

        answer = await eda_step.export_the_analysis(
            ctx, placement=BesideRoot(kind="beside_root", operator=CombineOp.INTERSECT)
        )

        result = returned(answer, EdaStepCreated)
        assert result.join == ExportJoin(
            combine_step_id=_graph(ctx).primary_root_id() or "",
            operator=CombineOp.INTERSECT,
            joined_step_id="step_k1",
        )
        assert summary_of(answer).data["action"] == (
            "Combined a step from the study (INTERSECT)"
        )

    async def test_a_strategy_with_two_roots_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))
        graph = _graph(ctx)
        graph.steps.update(flatten_tree(leaf("step_loose")))
        graph.recompute_roots()
        _wire(monkeypatch)

        with pytest.raises(ModelRetry) as raised:
            await eda_step.export_the_analysis(
                ctx,
                placement=BesideRoot(kind="beside_root", operator=CombineOp.INTERSECT),
            )

        message = str(raised.value)
        assert "step_c1" in message
        assert "step_loose" in message
