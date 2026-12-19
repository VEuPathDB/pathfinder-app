"""run_study_pca defers the work, its resumed result names the
components in one line, and the resume files its statistic as a fact."""

from __future__ import annotations

import inspect
from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import (
    DurableCall,
    DurableTaskResult,
    PendingDurableCall,
)
from assistant_core.tasks.declaration import durable_impl
from pydantic_ai.exceptions import CallDeferred
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest, UserPromptPart
from pydantic_ai.tools import RunContext, ToolDefinition

from strategist.ai.graph._lead_durable import record_durable_answers
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import eda_statistics
from strategist.ai.tools.standalone.eda_compute import EdaVariableSpecIn
from strategist.ai.tools.toolsets.eda import offered_with_comparison
from strategist.domain.eda_parts import EdaComputeSummary
from strategist.domain.eda_thread import EdaAnalysisFacts
from strategist.domain.statistic_facts import StatisticFact, StatisticRowFact
from strategist.jobs.impls import register_all_tools
from strategist.jobs.impls.eda_pca_impl import run_eda_dimensionality_reduction_impl
from strategist.tests._support.durable_dispatch import (
    DurableDispatch,
    capture_durable_dispatch,
)
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools.conftest import summary_chunks

_RESULT = {
    "statistic": {
        "id": "stat_1c2d3e4f",
        "kind": "pca",
        "title": "PCA of 12 samples",
        "rows": [
            {"name": "PC1", "value": "54.35%"},
            {"name": "PC2", "value": "12.79%"},
            {"name": "samples", "value": "12 samples"},
            {"name": "groups", "value": "3 groups"},
        ],
    },
    "guidance": eda_statistics.STATISTIC_GUIDANCE,
}


@pytest.fixture
def pca_ctx() -> RunContext[LeadDeps]:
    return lead_run_context(
        user_prompt="do the conditions separate", tool_call_id="call_pca"
    )


@pytest.fixture
def dispatch(monkeypatch: pytest.MonkeyPatch) -> DurableDispatch:
    return capture_durable_dispatch(monkeypatch)


async def test_calling_the_tool_defers_a_job_with_the_arguments_the_impl_reads(
    pca_ctx: RunContext[LeadDeps], dispatch: DurableDispatch
) -> None:
    with pytest.raises(CallDeferred):
        await eda_statistics.run_study_pca(
            pca_ctx,
            color_by_variable=EdaVariableSpecIn(
                entity_id="ENT_8151325d", variable_id="VAR_84f17484"
            ),
            value_variable_id="SEQUENCE_READ_COUNT_SENSE",
            caption="The samples by genotype on the first two components",
        )

    (created,) = dispatch.created
    assert created["tool_name"] == "run_study_pca"
    assert created["tool_call_id"] == "call_pca"
    assert created["estimated_duration_seconds"] == 120
    kwargs = created["args"]["kwargs"]
    assert kwargs["value_variable_id"] == "SEQUENCE_READ_COUNT_SENSE"
    assert kwargs["color_by_variable"] == {
        "entity_id": "ENT_8151325d",
        "variable_id": "VAR_84f17484",
    }
    assert kwargs["caption"] == "The samples by genotype on the first two components"
    assert len(dispatch.deferred) == 1


def test_the_tool_is_registered_in_the_worker_registry() -> None:
    register_all_tools()

    registered = durable_impl("run_study_pca")

    assert [inspect.unwrap(body) for body in (registered,) if body is not None] == [
        run_eda_dimensionality_reduction_impl
    ]


def test_the_resumed_result_names_both_components_in_one_line() -> None:
    chunks = eda_statistics._pca_chunks_from_result(
        {"status": "success", "result": _RESULT}, uuid4(), "call_pca"
    )

    (summary,) = summary_chunks(chunks)
    assert (summary.data["action"], summary.data["result"]) == (
        "Ran a PCA of the samples",
        "12 samples, 3 groups; PC1 explains 54.35% of the variance and PC2 12.79%",
    )


async def test_a_finished_reduction_files_its_statistic_on_resume() -> None:
    task_id = uuid4()
    state = PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="explore",
        user_prompt="do the conditions separate",
        user_message_id=uuid4(),
    )
    parked = PendingDurableCall(
        phase="explore",
        tool_call_id="call_pca",
        tool_name="run_study_pca",
        prior_messages_json=ModelMessagesTypeAdapter.dump_json(
            [ModelRequest(parts=[UserPromptPart(content="do the conditions separate")])]
        ).decode(),
        durable_calls=[
            DurableCall(
                tool_call_id="call_pca",
                tool_name="run_study_pca",
                task_id=task_id,
                durable_tool_name="run_study_pca",
            )
        ],
    )
    state.durable_result = DurableTaskResult(
        task_id=task_id, status="success", result=_RESULT
    )
    record_durable_answers(parked, state)

    assert state.domain.statistics == [
        StatisticFact(
            id="stat_1c2d3e4f",
            kind="pca",
            title="PCA of 12 samples",
            rows=[
                StatisticRowFact(name="PC1", value="54.35%"),
                StatisticRowFact(name="PC2", value="12.79%"),
                StatisticRowFact(name="samples", value="12 samples"),
                StatisticRowFact(name="groups", value="3 groups"),
            ],
        )
    ]


async def test_a_finished_comparison_unlocks_de_export_on_resume() -> None:
    task_id = uuid4()
    state = PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_prompt="run DE and export genes",
        user_message_id=uuid4(),
    )
    state.domain.eda_analysis = EdaAnalysisFacts(
        site_id="plasmodb",
        dataset_id="DS_5dacfed867",
        study_id="STUDY_5dacfed867",
        analysis_id="R0VfFaW",
        study_display_name="Female and male gametocyte",
        display_name="Female vs male",
        num_filters=0,
        num_computations=0,
        can_export_rows=True,
    )
    parked = PendingDurableCall(
        phase="single",
        tool_call_id="call_de",
        tool_name="run_study_comparison",
        prior_messages_json=ModelMessagesTypeAdapter.dump_json(
            [ModelRequest(parts=[UserPromptPart(content="run DE and export genes")])]
        ).decode(),
        durable_calls=[
            DurableCall(
                tool_call_id="call_de",
                tool_name="run_study_comparison",
                task_id=task_id,
                durable_tool_name="run_study_comparison",
            )
        ],
    )
    summary = EdaComputeSummary(
        method="DESeq",
        identifier_variable="Gene",
        value_variable="Sense Count",
        comparator_variable="life cycle stage",
        group_a=["female gametocyte"],
        group_b=["male gametocyte"],
    )
    state.durable_result = DurableTaskResult(
        task_id=task_id,
        status="success",
        result={
            "status": "complete",
            "genesTested": 5131,
            "retainedUp": 1375,
            "retainedDown": 1398,
            "comparison": {
                "groupA": ["female gametocyte"],
                "groupB": ["male gametocyte"],
            },
            "compute": summary.model_dump(by_alias=True, mode="json"),
        },
    )
    record_durable_answers(parked, state)

    assert state.domain.eda_analysis.compute == summary
    assert state.domain.eda_analysis.num_computations == 1

    ctx = lead_run_context(
        user_prompt="run DE and export genes", tool_call_id="call_de"
    )
    ctx.deps.state.domain.eda_analysis = state.domain.eda_analysis
    tool_def = ToolDefinition(name="export_de_genes")
    assert await offered_with_comparison(ctx, tool_def) is tool_def
