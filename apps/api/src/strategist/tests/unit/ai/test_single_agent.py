from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from typing import Any

import pytest
from langgraph.runtime import Runtime
from pydantic_ai import ApprovalRequired, RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from veupathdb.domain.parameters import PhyleticTree
from veupathdb_mcp.catalog import PhyleticExpressionResult, PhyleticPattern

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.graph import explore_node
from strategist.ai.graph._lead_model import LeadModelContext
from strategist.ai.graph.explore_node import make_explore_node
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single import tools
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS
from strategist.ai.tools.standalone import orthomcl_expressions
from strategist.ai.tools.standalone.orthomcl_expressions import WrittenExpression
from strategist.domain.modes import SINGLE_PHASE
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.agent_texts import held_tools
from strategist.tests._support.explore_turns import (
    chunks_of,
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests._support.stated import stated_tree
from strategist.tests._support.sub_agents import agent_tool_names
from strategist.tests._support.synthetic_taxonomy import pattern, synthetic_tree
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools._spec_contradiction_case import (
    MIC2,
    PERCENTILE,
    STATED_PERCENTILE,
    grounded_deps,
    measured_deps,
    serve_the_case_reads,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    combine,
    install_stub_api,
    leaf,
    session_with,
    stated_leaf,
)

_TOOLS = frozenset(
    {
        "search_for_searches",
        "get_search_overview",
        "get_parameter_options",
        "get_record_types",
        "read_experiment",
        "list_record_columns",
        "read_search_table",
        "read_gene_record",
        "get_live_strategy_state",
        "list_gene_sets",
        "ask_to_read_the_account",
        "read_my_strategies",
        "list_my_threads",
        "read_my_thread",
        "read_gene_set",
        "search_memory",
        "remember",
        "count_search",
        "genes_in_search",
        "count_by_column",
        "step_columns",
        "count_step_by_column",
        "build_strategy",
        "apply_operations",
        "update_leaf_params",
        "update_combine_operator",
        "delete_step",
        "replace_subtree",
        "get_strategy",
        "save_gene_set",
        "export_gene_set",
        "read_step_ids",
        "build_control_set",
        "list_control_sets",
        "read_control_set",
        "use_control_set",
        "read_gene_ids_from_gene_set",
        "read_gene_ids_from_strategy",
        "compare_variants_scored",
        "rename_strategy",
        "lookup_phyletic_codes",
        "list_transforms",
        "lookup_gene_records",
        "get_ai_expression_summary",
        "write_phyletic_expression",
        "suggest_next_steps",
        "check_strategy",
        "optimize_search_parameters",
        "search_eda_studies",
        "describe_eda_study",
        "open_eda_analysis",
        "set_eda_filters",
        "preview_eda_subset",
        "run_eda_compute",
        "run_eda_dimensionality_reduction",
        "read_eda_statistics",
    }
)


@dataclass
class _Asked:
    payloads: list[object] = field(default_factory=list)

    def summaries(self) -> list[str]:
        return [
            str(chunk["data"]["summary"])
            for chunk in chunks_of(self.payloads)
            if chunk["type"] == "data-tool-summary"
        ]


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> _Asked:
    held = _Asked()
    monkeypatch.setattr(tools, "get_stream_writer", lambda: held.payloads.append)
    return held


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    api = install_stub_api(monkeypatch)
    serve_the_case_reads(monkeypatch)
    return api


def _held_strategy() -> StrategySession:
    session = session_with(
        combine("c", leaf("a"), leaf("b")), {"a": 100, "b": 200, "c": 300}
    )
    ensure_sync_state(session).step_counts = {"a": 900, "b": 650, "c": 410}
    return session


def _context(session: StrategySession) -> RunContext[LeadDeps]:
    return lead_run_context(strategy_session=session, tool_call_id="call-write")


def _approved(ctx: RunContext[LeadDeps]) -> RunContext[LeadDeps]:
    return replace(ctx, tool_call_approved=True)


def test_the_single_agent_holds_every_tool_of_a_build_turn() -> None:
    assert agent_tool_names(build_single_agent()) == _TOOLS


def test_only_the_sweep_and_the_account_read_are_asked_before_they_are_sent() -> None:
    held = held_tools(build_single_agent())

    assert sorted(n for n, t in held.items() if t.requires_approval) == [
        "ask_to_read_the_account",
        "optimize_search_parameters",
    ]


def test_the_instructions_stay_short() -> None:
    assert len(SINGLE_INSTRUCTIONS) <= 6_000


def test_the_instructions_show_how_each_row_label_opens() -> None:
    openings = [
        '"Keep those',
        '"Add',
        '"Remove those',
        '"Drop <step>"',
        '"Replace <step> with <search> (<parameter>: <value>, ...)"',
        '"Set <parameter> to <value>, ... in <step>"',
    ]
    assert [o for o in openings if o not in SINGLE_INSTRUCTIONS] == []


async def test_a_build_over_a_strategy_asks_first_naming_its_steps_and_genes(
    asked: _Asked,
) -> None:
    session = _held_strategy()
    with pytest.raises(ApprovalRequired):
        await tools.build_strategy(_context(session), stated_leaf("n"))

    assert asked.summaries() == [
        "Replace the current strategy (3 steps, 410 genes) with a new one?"
    ]
    graph = session.graph
    assert graph is not None
    assert sorted(graph.steps) == ["a", "b", "c"]


async def test_an_approved_build_replaces_the_strategy_it_asked_about(
    asked: _Asked, stub_api: StubAPI
) -> None:
    session = _held_strategy()
    await tools.build_strategy(_approved(_context(session)), stated_leaf("n"))

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), stub_api.created_searches(), asked.summaries()) == (
        ["n"],
        ["GenesByTaxon"],
        [],
    )


async def test_a_first_build_runs_without_asking(
    asked: _Asked, stub_api: StubAPI
) -> None:
    session = session_with(leaf("x"), {})
    graph = session.graph
    assert graph is not None
    graph.steps.clear()
    graph.recompute_roots()

    await tools.build_strategy(_context(session), stated_leaf("n"))

    assert (sorted(graph.steps), asked.summaries()) == (["n"], [])
    assert stub_api.created_searches() == ["GenesByTaxon"]


async def test_a_replace_at_the_root_asks_first(asked: _Asked) -> None:
    with pytest.raises(ApprovalRequired):
        await tools.replace_subtree(_context(_held_strategy()), "c", stated_leaf("n"))

    assert asked.summaries() == [
        "Replace the current strategy (3 steps, 410 genes) with a new one?"
    ]


async def test_a_replace_of_one_step_runs_at_once(
    asked: _Asked, stub_api: StubAPI
) -> None:
    session = _held_strategy()
    await tools.replace_subtree(_context(session), "a", stated_leaf("n"))

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries()) == (["b", "c", "n"], [])
    assert 100 in stub_api.step_ids("delete_step")


async def test_a_delete_of_one_step_runs_at_once(
    asked: _Asked, stub_api: StubAPI
) -> None:
    session = _held_strategy()
    await tools.delete_step(_context(session), "a")

    graph = session.graph
    assert graph is not None
    assert (sorted(graph.steps), asked.summaries()) == (["b"], [])
    assert stub_api.step_ids("delete_step") == {100, 300}


async def test_a_value_change_with_no_spec_is_written(stub_api: StubAPI) -> None:
    deps = measured_deps()
    ctx = _context(deps.strategy_session)
    assert ctx.deps.state.domain.operational_spec is None

    await tools.update_leaf_params(ctx, MIC2, {PERCENTILE: 80})

    assert stub_api.search_configs() == [(104, {PERCENTILE: "80"})]


async def test_a_value_change_a_stored_spec_states_otherwise_is_written(
    stub_api: StubAPI,
) -> None:
    deps = grounded_deps(dict(STATED_PERCENTILE))
    ctx = _context(deps.strategy_session)
    ctx.deps.state.domain.operational_spec = deps.agent_state.operational_spec_draft

    await tools.update_leaf_params(ctx, MIC2, {PERCENTILE: 80})

    assert stub_api.search_configs() == [(104, {PERCENTILE: "80"})]


async def test_a_replace_that_drops_a_step_a_stored_spec_names_is_written(
    stub_api: StubAPI, asked: _Asked
) -> None:
    deps = measured_deps()
    ctx = _context(deps.strategy_session)
    ctx.deps.state.domain.operational_spec = deps.agent_state.operational_spec_draft

    await tools.replace_subtree(ctx, MIC2, stated_tree(leaf("n")))

    graph = deps.strategy_session.graph
    assert graph is not None
    assert ("n" in graph.steps, MIC2 in graph.steps, asked.summaries()) == (
        True,
        False,
        [],
    )


async def test_the_phyletic_expression_comes_back_as_the_text_the_site_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _tree(site_id: str) -> PhyleticTree | None:
        del site_id
        return synthetic_tree()

    async def _write(
        site_id: str, written: PhyleticPattern
    ) -> PhyleticExpressionResult:
        del written
        return PhyleticExpressionResult(
            site_id=site_id,
            expression="FERN>=2T",
            reading="at least 2 of the genomes of FERN",
            groups=17,
            codes=("FERN",),
            maximum_reads=0,
        )

    monkeypatch.setattr(orthomcl_expressions, "ortho_taxonomy", _tree)
    monkeypatch.setattr(orthomcl_expressions, "answer_phyletic_pattern", _write)
    ctx = lead_run_context(site_id="orthomcl")
    counted = pattern(
        {
            "kind": "count",
            "of": {"kind": "codes", "codes": ["FERN"]},
            "measure": "genomes",
            "condition": "at_least",
            "value": 2,
        }
    )

    written = returned(
        await tools.write_phyletic_expression(ctx, counted), WrittenExpression
    )

    assert (written.expression, written.groups) == ("FERN>=2T", 17)


_REPLACE_ARGS: dict[str, Any] = {"root": {"searchName": "GenesByTaxon"}}


def _replace_call(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del messages, info
    return ModelResponse(
        parts=[ToolCallPart("build_strategy", _REPLACE_ARGS, tool_call_id="call-b")]
    )


async def _replace_stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[DeltaToolCalls]:
    del messages, info
    yield {
        0: DeltaToolCall(
            name="build_strategy",
            json_args=json.dumps(_REPLACE_ARGS),
            tool_call_id="call-b",
        )
    }


def _replacing_model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(_replace_call, stream_function=_replace_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id="function:replace",
        reasoning_effort=None,
    )


async def test_the_single_node_parks_its_card_under_its_own_phase(
    monkeypatch: pytest.MonkeyPatch, asked: _Asked
) -> None:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _replacing_model)
    state = explore_state("Start over with every gene").model_copy(
        update={"mode": "build"}
    )
    runtime = Runtime(
        context=turn_runtime(
            user_id=state.user_id,
            strategy_session=_held_strategy(),
            build_agent="single",
        )
    )

    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    command = await node(state, runtime=runtime)

    park = update_of(command)["pending_approval"]
    assert (park.phase, park.tool_name) == (SINGLE_PHASE, "build_strategy")
    assert "tool-approval-request" in doubles.types()
    assert asked.summaries() == [
        "Replace the current strategy (3 steps, 410 genes) with a new one?"
    ]


async def test_a_resumed_single_turn_is_marked_as_a_build(
    monkeypatch: pytest.MonkeyPatch, asked: _Asked
) -> None:
    del asked
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _replacing_model)
    state = explore_state("Start over with every gene").model_copy(
        update={"mode": "build"}
    )
    runtime = Runtime(
        context=turn_runtime(
            user_id=state.user_id,
            strategy_session=_held_strategy(),
            build_agent="single",
        )
    )
    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    parked = await node(state, runtime=runtime)
    card = update_of(parked)["pending_approval"]
    answered = state.model_copy(
        update={
            "pending_approval": card,
            "approval_responses": {
                card.tool_call_id: ToolApprovalResponded(id="a-1", approved=False),
            },
        }
    )
    doubles.payloads.clear()

    await node(answered, runtime=runtime)

    routes = [c["data"] for c in doubles.of_type("data-turn-route")]
    assert routes == [{"route": "build"}]
