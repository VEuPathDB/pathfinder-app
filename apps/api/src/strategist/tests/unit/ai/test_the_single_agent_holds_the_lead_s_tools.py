from __future__ import annotations

from typing import Any

import pytest
from pydantic_ai import Tool
from pydantic_ai.exceptions import CallDeferred
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import DeferredToolRequests

from strategist.ai.agents.execution import build_execution_agent
from strategist.ai.agents.verification import build_verification_agent
from strategist.ai.graph._explore_turn import explore_park
from strategist.ai.lead.lead_agent import build_lead_agent
from strategist.ai.single import tools
from strategist.ai.single.agent import build_single_agent
from strategist.ai.tools.standalone import experiment
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.agent_texts import held_tools
from strategist.tests._support.durable_dispatch import capture_durable_dispatch
from strategist.tests._support.saved_controls import (
    SAVED_SET,
    SAVED_SET_ID,
    saved_set,
    serve_saved_controls,
)
from strategist.tests._support.sub_agents import agent_tool_names
from strategist.tests.unit.ai._single_turns import (
    held_strategy,
    single_context,
    stub_api,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI

__all__ = ["stub_api"]

_LEAD_PHASE_DISPATCH = frozenset(
    {
        "frame_problem",
        "edit_strategy",
        "recover_failed_steps",
        "verify_strategy",
        "read_ledger_section",
        "propose_changes",
    }
)
_BUILD_PASS_SCRATCH = frozenset(
    {
        "think",
        "note",
        "read_note",
        "update_note",
        "delete_note",
        "list_notes",
        "search_notes",
        "pin_note",
        "unpin_note",
        "promote_to_memory",
        "request_search_inspection",
    }
)


def test_the_single_agent_lacks_only_the_lead_s_phase_dispatch() -> None:
    lacking = agent_tool_names(build_lead_agent()) - agent_tool_names(
        build_single_agent()
    )

    assert lacking == _LEAD_PHASE_DISPATCH


def test_the_single_agent_lacks_only_the_build_pass_s_scratch() -> None:
    lacking = agent_tool_names(build_execution_agent()) - agent_tool_names(
        build_single_agent()
    )

    assert lacking == _BUILD_PASS_SCRATCH


def test_the_control_test_is_registered_as_the_verify_pass_registers_it() -> None:
    def options(tool: Tool[Any]) -> tuple[object, ...]:
        return (tool.requires_approval, tool.sequential, tool.max_retries)

    single = held_tools(build_single_agent())["run_control_tests_on_step"]
    verify = held_tools(build_verification_agent())["run_control_tests_on_step"]

    assert options(single) == options(verify) == (False, True, 3)


async def test_a_control_test_parks_under_the_single_phase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatch = capture_durable_dispatch(monkeypatch)
    serve_saved_controls(monkeypatch, experiment, saved_set(["PF3D7_0100100"]))
    ctx = single_context(held_strategy(), tool_call_id="call-controls")
    ctx.deps.state.domain.control_sets = [SAVED_SET]

    with pytest.raises(CallDeferred):
        await tools.run_control_tests_on_step(ctx, 300, SAVED_SET_ID)

    call = ToolCallPart(
        "run_control_tests_on_step",
        {"wdk_step_id": 300, "control_set_id": SAVED_SET_ID},
        tool_call_id="call-controls",
    )
    park = explore_park(
        DeferredToolRequests(calls=[call]), ctx.deps, [], phase=SINGLE_PHASE
    )
    assert park is not None
    assert (park.phase, park.tool_name, len(dispatch.deferred)) == (
        SINGLE_PHASE,
        "run_control_tests_on_step",
        1,
    )


async def test_a_step_rename_is_written(stub_api: StubAPI) -> None:
    session = held_strategy()

    await tools.update_step_metadata(single_context(session), "a", "Kinases")

    graph = session.graph
    assert graph is not None
    renamed = [
        c.kwargs
        for c in stub_api.named("update_step_properties")
        if c.kwargs["step_id"] == 100
    ]
    assert graph.steps["a"].display_name == "Kinases"
    assert [c["custom_name"] for c in renamed] == ["Kinases"]


async def test_a_step_filter_is_written_to_the_site(stub_api: StubAPI) -> None:
    session = held_strategy()

    await tools.add_step_filter(
        single_context(session),
        "a",
        "gene_boolean_filter_array",
        {"values": ["yes"]},
    )

    [call] = stub_api.named("update_step_search_config")
    filters = call.kwargs["search_config"].filters
    assert (call.kwargs["step_id"], "gene_boolean_filter_array") == (
        100,
        filters[-1].name,
    )
