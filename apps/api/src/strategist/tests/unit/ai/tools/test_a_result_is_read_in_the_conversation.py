from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import pytest
from assistant_core.graph.turn_state import (
    DurableCall,
    DurableTaskResult,
    PendingDurableCall,
)
from pydantic_ai import Agent, DeferredToolRequests, RunContext, Tool
from pydantic_ai.exceptions import CallDeferred, ModelRetry
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk
from veupathdb.wdk import WDKStepTree
from veupathdb_mcp.records import NameKind, UnknownNameError

from strategist.ai.capabilities.tool_reasons import ToolReasons
from strategist.ai.graph._lead_durable import record_durable_answers
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import result_table
from strategist.ai.tools.standalone.enrichment import (
    enrichment_chunks_from_result,
    run_enrichment,
)
from strategist.ai.tools.standalone.result_table import read_result_table
from strategist.domain.strategy.session import StrategySession
from strategist.services.enrichment import AnalysisTerms, StepEnrichment
from strategist.services.export.step_report import StepRows
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.durable_dispatch import (
    DurableDispatch,
    capture_durable_dispatch,
)
from strategist.tests.unit.ai._single_turns import held_strategy, single_context
from strategist.tests.unit.ai.tools.conftest import summary_chunks

_ROOT = 300
_TASK = UUID("00000000-0000-0000-0000-0000000000e1")
_AMA1 = "PF3D7_1133400"


def _rooted() -> StrategySession:
    session = held_strategy()
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=_ROOT)
    return session


@dataclass
class _Rows:
    asked: list[tuple[str, int, tuple[str, ...]]] = field(default_factory=list)
    refused: str | None = None

    async def read(
        self, site_id: str, wdk_step_id: int, columns: Sequence[str] = ()
    ) -> StepRows:
        if self.refused is not None:
            raise UnknownNameError(
                NameKind.COLUMN, self.refused, ["gene_product"], "The report"
            )
        self.asked.append((site_id, wdk_step_id, tuple(columns)))
        return StepRows(
            wdk_step_id=wdk_step_id,
            record_class="transcript",
            columns=("primary_key", "gene_product"),
            rows=[{"id": _AMA1, "gene_product": "apical membrane antigen 1"}],
            gene_ids=[_AMA1],
            total=410,
        )


@pytest.fixture
def rows(monkeypatch: pytest.MonkeyPatch) -> _Rows:
    held = _Rows()
    monkeypatch.setattr(result_table, "read_step_rows", held.read)
    return held


@pytest.fixture
def dispatch(monkeypatch: pytest.MonkeyPatch) -> DurableDispatch:
    return capture_durable_dispatch(monkeypatch)


def _said(chunks: Sequence[BaseChunk]) -> list[tuple[object, object]]:
    return [(c.data["action"], c.data["result"]) for c in summary_chunks(chunks)]


def _deferred_kwargs(held: DurableDispatch) -> object:
    return held.deferred[0]["args"]["kwargs"]


async def test_the_table_of_the_result_reads_its_root_and_lists_its_genes(
    rows: _Rows,
) -> None:
    ctx = single_context(_rooted())

    answered = await read_result_table(ctx, columns=["gene_product"])

    assert rows.asked == [("plasmodb", _ROOT, ("gene_product",))]
    assert StepRows.model_validate(answered.return_value).rows == [
        {"id": _AMA1, "gene_product": "apical membrane antigen 1"}
    ]
    assert ctx.deps.turn_markers.listed_from(_AMA1) == _ROOT
    assert _said(answered.metadata or []) == [
        ("Read the table of the result", "1 of 410 genes")
    ]


async def test_a_table_with_no_built_result_is_sent_back(rows: _Rows) -> None:
    with pytest.raises(ModelRetry, match="no step on the site yet"):
        await read_result_table(single_context(StrategySession("plasmodb")))

    assert rows.asked == []


async def test_a_column_the_report_does_not_offer_is_sent_back(rows: _Rows) -> None:
    rows.refused = "overview"

    with pytest.raises(ModelRetry, match="overview"):
        await read_result_table(single_context(_rooted()), columns=["overview"])


async def test_an_enrichment_defers_on_the_result_step(
    dispatch: DurableDispatch,
) -> None:
    with pytest.raises(CallDeferred):
        await run_enrichment(single_context(_rooted()))

    assert _deferred_kwargs(dispatch) == {
        "wdk_step_id": _ROOT,
        "analyses": ["go_function", "go_component", "go_process", "pathway", "word"],
        "organism": None,
        "step_name": "the result",
    }


async def test_an_enrichment_with_no_built_result_starts_nothing(
    dispatch: DurableDispatch,
) -> None:
    with pytest.raises(ModelRetry, match="no step on the site yet"):
        await run_enrichment(single_context(StrategySession("plasmodb")))

    assert dispatch.deferred == []


async def test_an_enrichment_of_a_step_the_strategy_does_not_hold_starts_nothing(
    dispatch: DurableDispatch,
) -> None:
    with pytest.raises(ModelRetry):
        await run_enrichment(single_context(_rooted()), wdk_step_id=999)

    assert dispatch.deferred == []


def test_a_finished_enrichment_says_how_many_terms_each_analysis_found() -> None:
    enriched = StepEnrichment(
        wdk_step_id=_ROOT,
        step_name="the result",
        analyses=[
            AnalysisTerms(
                analysis_type="go_process", genes_analyzed=80, terms_found=51
            ),
            AnalysisTerms(analysis_type="pathway", genes_analyzed=80, terms_found=2),
        ],
    )
    resumed = {
        "status": "success",
        "result": enriched.model_dump(by_alias=True, mode="json"),
    }

    chunks = enrichment_chunks_from_result(resumed, _TASK, "call_1")

    assert _said(chunks) == [
        (
            "Ran the site's enrichment on the result",
            "GO biological process: 51 terms; pathway: 2 terms",
        )
    ]


def test_a_failed_enrichment_says_nothing() -> None:
    assert enrichment_chunks_from_result({"status": "failed"}, _TASK, "call_1") == []


def test_an_enrichment_of_a_leaf_names_the_step() -> None:
    enriched = StepEnrichment(
        wdk_step_id=11,
        step_name="Genes by text",
        analyses=[AnalysisTerms(analysis_type="pathway", terms_found=2)],
    )
    resumed = {"status": "success", "result": enriched.model_dump(by_alias=True)}

    assert _said(enrichment_chunks_from_result(resumed, _TASK, "call_1")) == [
        ("Ran the site's enrichment on Genes by text", "pathway: 2 terms")
    ]


def test_an_enrichment_the_site_refused_says_why() -> None:
    refusal = "The result holds genes of 2 organisms: A, B. Name one."
    enriched = StepEnrichment(
        wdk_step_id=_ROOT,
        step_name="the result",
        analyses=[
            AnalysisTerms(analysis_type="go_process", error=refusal, refused=True),
            AnalysisTerms(analysis_type="pathway", error=refusal, refused=True),
        ],
    )
    resumed = {"status": "success", "result": enriched.model_dump(by_alias=True)}

    chunks = enrichment_chunks_from_result(resumed, _TASK, "call_1")

    assert [(c.data["result"], c.data["status"]) for c in summary_chunks(chunks)] == [
        (f"Refused: {refusal.rstrip('.')}", "warn")
    ]


def test_an_enrichment_the_site_failed_is_not_called_a_refusal() -> None:
    failure = "Analysis 9 did not complete within 600s"
    enriched = StepEnrichment(
        wdk_step_id=_ROOT,
        step_name="the result",
        analyses=[
            AnalysisTerms(analysis_type="go_process", error=failure),
            AnalysisTerms(analysis_type="pathway", error="x", refused=True),
        ],
    )
    resumed = {"status": "success", "result": enriched.model_dump(by_alias=True)}

    chunks = enrichment_chunks_from_result(resumed, _TASK, "call_1")

    assert [c.data["result"] for c in summary_chunks(chunks)] == [f"Failed: {failure}"]


def test_an_enrichment_tool_has_a_return_schema() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        schema = Tool(run_enrichment).function_schema.return_schema

    assert schema == {"additionalProperties": True, "type": "object"}


def _calling(*calls: tuple[str, dict[str, Any]]) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del info
        made = sum(isinstance(m, ModelResponse) for m in messages)
        if made < len(calls):
            name, args = calls[made]
            return ModelResponse(
                parts=[ToolCallPart(name, args, tool_call_id=f"c{made}")]
            )
        return ModelResponse(parts=[TextPart("done")])

    return FunctionModel(respond)


def _agent(model: FunctionModel) -> Agent[LeadDeps, str | DeferredToolRequests]:
    return Agent(
        model,
        deps_type=LeadDeps,
        output_type=[str, DeferredToolRequests],
        tools=[
            Tool(read_result_table),
            Tool(run_enrichment, sequential=True),
        ],
        capabilities=[ToolReasons[LeadDeps]()],
    )


def _retries(messages: list[ModelMessage]) -> list[str]:
    return [
        str(part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart) and part.outcome != "success"
    ]


@pytest.mark.foreign_tool_names
async def test_a_table_read_with_a_reason_runs_without_it(rows: _Rows) -> None:
    ctx: RunContext[LeadDeps] = single_context(_rooted())
    model = _calling(
        (
            "read_result_table",
            {"reason": "Name the products", "columns": ["gene_product"]},
        )
    )

    result = await _agent(model).run("go", deps=ctx.deps)

    assert (_retries(result.all_messages()), rows.asked) == (
        [],
        [("plasmodb", _ROOT, ("gene_product",))],
    )


@pytest.mark.foreign_tool_names
async def test_an_enrichment_with_a_reason_defers_without_it(
    dispatch: DurableDispatch,
) -> None:
    ctx: RunContext[LeadDeps] = single_context(_rooted())
    model = _calling(
        ("run_enrichment", {"reason": "What these genes do", "analyses": ["pathway"]})
    )

    result = await _agent(model).run("go", deps=ctx.deps)

    assert isinstance(result.output, DeferredToolRequests)
    assert _deferred_kwargs(dispatch) == {
        "wdk_step_id": _ROOT,
        "analyses": ["pathway"],
        "organism": None,
        "step_name": "the result",
    }


def test_a_finished_enrichment_lists_the_genes_its_terms_name() -> None:
    state = PipelineState(
        conversation_id=_TASK,
        user_id=_TASK,
        site_id="plasmodb",
        mode="explore",
        user_prompt="what do these genes do",
    )
    term = {
        "termId": "ec00071",
        "termName": "Fatty acid degradation",
        "geneCount": 3,
        "backgroundCount": 21,
        "foldEnrichment": 14.8,
        "oddsRatio": 26.77,
        "pValue": 0.0007,
        "fdr": 0.004,
        "bonferroni": 0.004,
        "genes": ["PF3D7_0215000", "PF3D7_0215300", "PF3D7_0301000"],
    }
    parked = PendingDurableCall(
        phase="explore",
        tool_call_id="call_enrich",
        tool_name="run_enrichment",
        prior_messages_json="[]",
        durable_calls=[
            DurableCall(
                tool_call_id="call_enrich",
                tool_name="run_enrichment",
                task_id=_TASK,
                durable_tool_name="run_enrichment",
            )
        ],
    )
    state.durable_result = DurableTaskResult(
        task_id=_TASK,
        status="success",
        result={
            "wdkStepId": _ROOT,
            "stepName": "the result",
            "analyses": [
                {
                    "analysisType": "pathway",
                    "genesAnalyzed": 80,
                    "termsFound": 1,
                    "terms": [term],
                }
            ],
        },
    )

    record_durable_answers(parked, state)

    assert [
        state.turn_markers.listed_from(g)
        for g in ["PF3D7_0215000", "PF3D7_0301000", "PF3D7_9999999"]
    ] == [_ROOT, _ROOT, None]
