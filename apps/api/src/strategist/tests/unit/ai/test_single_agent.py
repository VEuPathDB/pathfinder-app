from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from langgraph.runtime import Runtime
from pydantic_ai import Tool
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
from strategist.ai.lead.lead_agent import build_lead_agent
from strategist.ai.single import tools
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.instructions import SINGLE_INSTRUCTIONS
from strategist.ai.tools.standalone import orthomcl_expressions
from strategist.ai.tools.standalone.orthomcl_expressions import WrittenExpression
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.agent_texts import held_tools
from strategist.tests._support.explore_turns import (
    explore_state,
    install_explore_doubles,
    update_of,
)
from strategist.tests._support.run_context import lead_run_context, turn_runtime
from strategist.tests._support.sub_agents import agent_tool_names
from strategist.tests._support.synthetic_taxonomy import pattern, synthetic_tree
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai._single_turns import (
    REPLACE_QUESTION,
    Asked,
    asked,
    held_strategy,
)

__all__ = ["asked"]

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
        "clear_strategy",
        "update_step_metadata",
        "add_step_filter",
        "compare_search_variants",
        "run_control_tests_on_step",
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
        "create_eda_step",
        "ask_eda_cut",
        "consult_user",
        "undo_last_change",
        "insert_saved_strategy",
        "separate_controls",
        "adopt_separating_strategy",
    }
)


def test_the_single_agent_holds_every_tool_of_a_build_turn() -> None:
    assert agent_tool_names(build_single_agent()) == _TOOLS


def test_only_the_runs_the_card_and_the_account_read_are_asked_on_a_card() -> None:
    held = held_tools(build_single_agent())

    assert sorted(n for n, t in held.items() if t.requires_approval) == [
        "ask_to_read_the_account",
        "consult_user",
        "optimize_search_parameters",
        "separate_controls",
    ]


@pytest.mark.parametrize("name", ["consult_user", "separate_controls"])
def test_a_card_the_lead_shares_is_registered_as_the_lead_registers_it(
    name: str,
) -> None:
    single = held_tools(build_single_agent())[name]
    lead = held_tools(build_lead_agent())[name]

    def options(tool: Tool[Any]) -> tuple[object, ...]:
        return (
            tool.requires_approval,
            tool.sequential,
            tool.max_retries,
            tool.args_validator,
        )

    assert options(single) == options(lead)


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
    monkeypatch: pytest.MonkeyPatch, asked: Asked
) -> None:
    doubles = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _replacing_model)
    state = explore_state("Start over with every gene").model_copy(
        update={"mode": "build"}
    )
    runtime = Runtime(
        context=turn_runtime(
            user_id=state.user_id,
            strategy_session=held_strategy(),
            build_agent="single",
        )
    )

    node = make_explore_node(build_agent=build_single_agent, phase=SINGLE_PHASE)
    command = await node(state, runtime=runtime)

    park = update_of(command)["pending_approval"]
    assert (park.phase, park.tool_name) == (SINGLE_PHASE, "build_strategy")
    assert "tool-approval-request" in doubles.types()
    assert asked.summaries() == [REPLACE_QUESTION]


async def test_a_resumed_single_turn_is_marked_as_a_build(
    monkeypatch: pytest.MonkeyPatch, asked: Asked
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
            strategy_session=held_strategy(),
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
