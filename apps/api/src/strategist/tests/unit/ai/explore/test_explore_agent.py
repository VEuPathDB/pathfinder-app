from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from assistant_core.models.scripted import detect_role
from pydantic import SecretStr
from pydantic_ai import RunContext, Tool
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.toolsets.function import FunctionToolset

from strategist.ai.explore import explore_agent, shared_toolsets
from strategist.ai.explore.explore_agent import (
    build_explore_agent,
    build_explore_toolset,
)
from strategist.ai.explore.explore_model import resolve_explore_model_context
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.descriptions import CONSULT_DESCRIPTION
from strategist.ai.single.tools import build_single_toolset
from strategist.ai.tools.toolsets import eda
from strategist.domain.provider_keys import ProviderKeyring
from strategist.platform.config import get_settings
from strategist.platform.model_keys import attach_keyring
from strategist.tests._support.instructions import pinned_instructions
from strategist.tests._support.provider_wire import (
    ProviderWire,
    allow_requests_to_the_wire,
)
from strategist.tests._support.sub_agents import agent_info_of, agent_tool_names
from strategist.tests.unit.ai.tools.conftest import unwrap_function_toolset
from strategist_scripted.models import _ROLES

TERRA = "openai:gpt-6.1-terra"
FABLE = "anthropic:claude-fable-5-1"


@pytest.fixture
def _cloud_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    allow_requests_to_the_wire(monkeypatch)
    settings = get_settings()
    monkeypatch.setattr(settings, "strategist_chat_provider", "openai", raising=False)
    monkeypatch.setattr(settings, "openai_api_key", "deployment-openai")
    monkeypatch.setattr(settings, "default_provider", "openai", raising=False)


def _explore_tools() -> FunctionToolset[Any]:
    return unwrap_function_toolset(build_explore_toolset())


def test_explore_holds_no_tool_that_writes_the_strategy() -> None:
    assert agent_tool_names(build_explore_agent()) == {
        "propose_readings",
        "suggest_questions",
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
        "export_result",
        "read_result_table",
        "run_enrichment",
        "search_memory",
        "remember",
        "search_eda_studies",
        "describe_eda_study",
        "open_eda_analysis",
        "set_eda_filters",
        "preview_eda_subset",
        "run_eda_compute",
        "run_eda_dimensionality_reduction",
        "read_eda_statistics",
        "optimize_search_parameters",
    }


async def _writes_a_step(ctx: RunContext[LeadDeps]) -> str:
    del ctx
    return "written"


def test_a_tool_new_to_a_shared_toolset_does_not_reach_explore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _with_a_writer(
        build: Callable[[], AbstractToolset[LeadDeps]],
    ) -> Callable[[], AbstractToolset[LeadDeps]]:
        return lambda: FunctionToolset[LeadDeps](
            tools=[
                *unwrap_function_toolset(build()).tools.values(),
                Tool(_writes_a_step),
            ]
        )

    monkeypatch.setattr(eda, "build_toolset", _with_a_writer(eda.build_toolset))
    monkeypatch.setattr(
        explore_agent,
        "build_sweep_toolset",
        _with_a_writer(shared_toolsets.build_sweep_toolset),
    )

    assert "_writes_a_step" not in agent_tool_names(build_explore_agent())


def test_only_the_account_ask_needs_the_researchers_yes() -> None:
    tools = _explore_tools().tools

    assert [n for n, t in sorted(tools.items()) if t.requires_approval] == [
        "ask_to_read_the_account"
    ]


def test_the_mock_reads_explore_as_its_own_role() -> None:
    assert detect_role(agent_info_of(build_explore_agent()), _ROLES) == "explore"


@pytest.mark.usefixtures("_cloud_provider")
@pytest.mark.parametrize(
    ("tier", "model_id"),
    [("default", "openai:gpt-6-luna"), ("balanced", TERRA)],
)
def test_explore_runs_on_the_deployment_tier_s_model(
    monkeypatch: pytest.MonkeyPatch, tier: str, model_id: str
) -> None:
    monkeypatch.setattr(get_settings(), "default_tier", tier, raising=False)

    resolved = resolve_explore_model_context(
        build_explore_agent(), model_override=None, reasoning_effort=None
    )

    assert resolved.model_id == model_id


@pytest.mark.usefixtures("_cloud_provider")
def test_a_picked_explore_model_wins() -> None:
    own = ProviderKeyring(active={"anthropic": SecretStr("sk-ant-user-sentinel-0")})

    with attach_keyring(own, build=ProviderWire().build):
        resolved = resolve_explore_model_context(
            build_explore_agent(), model_override=FABLE, reasoning_effort="high"
        )

    assert (resolved.model_id, resolved.reasoning_effort) == (FABLE, "high")


def test_the_mock_deployment_runs_the_mock_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        get_settings(), "strategist_chat_provider", "mock", raising=False
    )

    resolved = resolve_explore_model_context(
        build_explore_agent(), model_override=None, reasoning_effort=None
    )

    assert (resolved.model_id, resolved.reasoning_effort) == ("mock:explore", None)


def test_a_readings_count_takes_one_reading_at_least() -> None:
    schema = _explore_tools().tools["propose_readings"].function_schema.json_schema

    assert (schema["required"], schema["properties"]["readings"]["minItems"]) == (
        ["readings"],
        1,
    )


def test_a_question_row_set_holds_one_to_three_questions() -> None:
    schema = _explore_tools().tools["suggest_questions"].function_schema.json_schema
    questions = schema["properties"]["questions"]

    assert (questions["minItems"], questions["maxItems"]) == (1, 3)


def test_the_single_agents_card_keeps_its_own_description() -> None:
    single = unwrap_function_toolset(build_single_toolset()).tools["consult_user"]

    assert single.description == CONSULT_DESCRIPTION


def test_explore_reads_the_pages_the_message_links_to() -> None:
    pinned = pinned_instructions(build_explore_agent())

    assert pinned.index("pinned_linked_pages") == pinned.index("pinned_user_prompt") + 1
