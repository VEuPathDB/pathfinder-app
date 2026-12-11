from __future__ import annotations

from collections.abc import Callable

import pytest
from assistant_core.models.scripted import detect_role
from pydantic import SecretStr
from pydantic_ai import RunContext, Tool
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai.toolsets.function import FunctionToolset

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single import agent as single_agent
from strategist.ai.single import shared_toolsets
from strategist.ai.single.agent import build_single_agent
from strategist.ai.single.descriptions import CONSULT_DESCRIPTION
from strategist.ai.single.model import resolve_explore_model_context
from strategist.ai.single.tools import build_single_toolset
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


async def _writes_a_step(ctx: RunContext[LeadDeps]) -> str:
    del ctx
    return "written"


def test_a_tool_new_to_the_sweep_toolset_is_filtered_by_shared_pin(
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

    monkeypatch.setattr(
        single_agent,
        "build_sweep_toolset",
        _with_a_writer(shared_toolsets.build_sweep_toolset),
    )

    assert "_writes_a_step" not in agent_tool_names(build_single_agent())


def test_the_mock_reads_single_as_its_role() -> None:
    assert detect_role(agent_info_of(build_single_agent()), _ROLES) == "single"


@pytest.mark.usefixtures("_cloud_provider")
@pytest.mark.parametrize(
    ("tier", "model_id"),
    [("default", "openai:gpt-6-luna"), ("balanced", TERRA)],
)
def test_single_runs_on_the_deployment_tier_s_model(
    monkeypatch: pytest.MonkeyPatch, tier: str, model_id: str
) -> None:
    monkeypatch.setattr(get_settings(), "default_tier", tier, raising=False)

    resolved = resolve_explore_model_context(
        build_single_agent(), model_override=None, reasoning_effort=None
    )

    assert resolved.model_id == model_id


@pytest.mark.usefixtures("_cloud_provider")
def test_a_picked_model_wins() -> None:
    own = ProviderKeyring(active={"anthropic": SecretStr("sk-ant-user-sentinel-0")})

    with attach_keyring(own, build=ProviderWire().build):
        resolved = resolve_explore_model_context(
            build_single_agent(), model_override=FABLE, reasoning_effort="high"
        )

    assert (resolved.model_id, resolved.reasoning_effort) == (FABLE, "high")


def test_the_mock_deployment_runs_the_mock_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        get_settings(), "strategist_chat_provider", "mock", raising=False
    )

    resolved = resolve_explore_model_context(
        build_single_agent(), model_override=None, reasoning_effort=None
    )

    assert (resolved.model_id, resolved.reasoning_effort) == ("mock:explore", None)


def test_the_single_agents_card_keeps_its_own_description() -> None:
    single = unwrap_function_toolset(build_single_toolset()).tools["consult_user"]

    assert single.description == CONSULT_DESCRIPTION


def test_single_reads_the_pages_the_message_links_to() -> None:
    pinned = pinned_instructions(build_single_agent())

    assert pinned.index("pinned_linked_pages") == pinned.index("pinned_user_prompt") + 1
