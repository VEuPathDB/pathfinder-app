"""``create_study_step`` puts the export in the place of a step already held."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.errors import ValidationError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import _eda_step_cut, eda_step
from strategist.ai.tools.standalone._eda_step_arguments import InPlaceOf
from strategist.ai.tools.standalone._eda_step_export import EdaStepCreated
from strategist.domain.strategy.operations.apply import ApplyError
from strategist.tests._support.eda_step_doubles import (
    bound,
    read_detail,
    recording_commit,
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


def _wire(monkeypatch: pytest.MonkeyPatch, *, commit: object | None = None) -> None:
    monkeypatch.setattr(_eda_step_cut, "open_analysis_of", bound)
    monkeypatch.setattr(_eda_step_cut, "read_analysis", read_detail)
    wire_gene_count(monkeypatch)
    if commit is not None:
        monkeypatch.setattr(eda_step, "apply_operations_and_commit", commit)


_BATCH_REFUSAL = "a replaced subtree would leave the strategy holding []"


def _lead_ctx_over(root: StrategyStepNode) -> RunContext[LeadDeps]:
    """A Lead context whose session already holds a strategy."""
    return lead_run_context(
        user_prompt="export the febrile subset", strategy_session=session_with(root, {})
    )


class TestAnExportThatTakesAStepsPlace:
    async def test_replace_step_id_builds_a_replace_subtree_operation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))
        applied: list[Any] = []
        _wire(monkeypatch, commit=recording_commit(applied))

        await eda_step.export_the_analysis(
            ctx, placement=InPlaceOf(kind="replace", replace_step_id="step_k2")
        )

        op = applied[0][0]
        assert op.kind == "replaceSubtree"
        assert op.step_id == "step_k2"
        assert (
            op.subtree.search_name
            == "GenesByPhenotypeEdaSubset_PlasmoDB_Rod_Mal_Phenotype_RSRC"
        )

    async def test_the_result_names_the_step_it_replaced(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))
        applied: list[Any] = []
        _wire(monkeypatch, commit=recording_commit(applied, dropped=["step_k2"]))

        answer = await eda_step.export_the_analysis(
            ctx, placement=InPlaceOf(kind="replace", replace_step_id="step_k2")
        )

        result = returned(answer, EdaStepCreated)
        assert result.replaced_step_id == "step_k2"
        assert result.dropped_step_ids == ["step_k2"]

    async def test_a_step_the_strategy_does_not_hold_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))
        _wire(monkeypatch)

        with pytest.raises(ModelRetry) as excinfo:
            await eda_step.export_the_analysis(
                ctx, placement=InPlaceOf(kind="replace", replace_step_id="step_gone")
            )

        message = str(excinfo.value)
        assert "step_gone" in message
        assert "It holds step_c1, step_k1, step_k2." in message


class TestAReplacementThatReachesTheCommit:
    """The write passes the spec guard, so the export lands in the tree."""

    async def test_the_export_takes_the_place_of_the_step_it_replaces(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api = install_stub_api(monkeypatch)
        ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))
        _wire(monkeypatch)
        graph = ctx.deps.runtime.strategy_session.graph
        assert graph is not None

        answer = await eda_step.export_the_analysis(
            ctx, placement=InPlaceOf(kind="replace", replace_step_id="step_k2")
        )

        result = returned(answer, EdaStepCreated)
        exported = result.step_id
        assert graph.steps["step_c1"].secondary_input_id == exported
        assert "step_k2" not in graph.steps
        assert result.replaced_step_id == "step_k2"
        assert result.dropped_step_ids == ["step_k2"]
        assert api.created_searches() == [
            "GenesByTaxon",
            "GenesByPhenotypeEdaSubset_PlasmoDB_Rod_Mal_Phenotype_RSRC",
        ]


async def test_a_refused_replacement_leaves_the_strategy_as_it_found_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A write the site refuses leaves the strategy as it was."""
    ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))

    async def refusing_commit(*, deps: object, ops: list[Any]) -> None:
        del deps, ops
        raise ValidationError(title="VEuPathDB refused the step", detail="no")

    _wire(monkeypatch, commit=refusing_commit)

    with pytest.raises(ModelRetry):
        await eda_step.export_the_analysis(
            ctx, placement=InPlaceOf(kind="replace", replace_step_id="step_k2")
        )

    graph = ctx.deps.runtime.strategy_session.graph
    assert graph is not None
    assert "step_k2" in graph.steps


async def test_a_batch_the_graph_refuses_comes_back_as_a_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other write tools answer a refused batch with a retry, and so does this."""
    ctx = _lead_ctx_over(combine("step_c1", leaf("step_k1"), leaf("step_k2")))

    async def refusing_commit(*, deps: object, ops: list[Any]) -> None:
        del deps, ops
        raise ApplyError(_BATCH_REFUSAL)

    _wire(monkeypatch, commit=refusing_commit)

    with pytest.raises(ModelRetry) as excinfo:
        await eda_step.export_the_analysis(
            ctx, placement=InPlaceOf(kind="replace", replace_step_id="step_k2")
        )

    message = str(excinfo.value)
    assert message.startswith("One operation this export writes was refused")
    assert "a replaced subtree would leave" in message
    assert "Nothing was applied" in message
    graph = ctx.deps.runtime.strategy_session.graph
    assert graph is not None
    assert "step_k2" in graph.steps
