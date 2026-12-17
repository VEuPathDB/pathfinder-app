"""Unit tests for per-provider balanced/fast Plan & execute model pairs."""

from __future__ import annotations

from uuid import uuid4

import pytest

from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.assistants.strategist_spec import STRATEGIST_CHECKPOINT_TYPES
from strategist.domain.execution_plan import (
    ExecutionPlan,
    ExecutionPlanStep,
    PlanStepStatus,
)
from strategist.platform.model_catalog import deployment_may_pay
from strategist.platform.tiers import (
    plan_execute_pairs,
    resolve_plan_execute_pair,
)
from strategist.transport.http.routers.tiers import list_tiers


def test_plan_execute_pairs_match_balanced_planner_and_fast_executor() -> None:
    pairs = plan_execute_pairs()
    assert {
        provider: (pair.planner.model_id, pair.executor.model_id)
        for provider, pair in pairs.items()
    } == {
        "openai": ("openai:gpt-6.1-terra", "openai:gpt-6-luna"),
        "anthropic": ("anthropic:claude-sonnet-5-5", "anthropic:claude-haiku-5-5"),
        "google": ("google:gemini-3.8-flash", "google:gemini-3.5-flash-lite"),
    }
    for pair in pairs.values():
        assert deployment_may_pay(pair.planner.model_id) is True
        assert deployment_may_pay(pair.executor.model_id) is True


def test_resolve_plan_execute_pair_falls_back_on_unknown_provider() -> None:
    resolved = resolve_plan_execute_pair("anthropic")
    assert resolved.planner.model_id == "anthropic:claude-sonnet-5-5"
    assert resolved.executor.model_id == "anthropic:claude-haiku-5-5"

    fallback = resolve_plan_execute_pair("ollama")
    assert fallback in plan_execute_pairs().values()


async def test_tiers_endpoint_exposes_plan_execute_pairs() -> None:
    response = await list_tiers()
    assert set(response.plan_execute_pairs) == {"openai", "anthropic", "google"}
    assert set(response.own_key_plan_execute_pairs) == {
        "openai",
        "anthropic",
        "google",
    }
    assert (
        response.plan_execute_pairs["google"].planner.model_id
        == "google:gemini-3.8-flash"
    )
    assert (
        response.plan_execute_pairs["google"].executor.model_id
        == "google:gemini-3.5-flash-lite"
    )


def test_chat_request_body_carries_execution_options_with_safe_defaults() -> None:
    default_body = ChatRequestBody.model_validate(
        {"conversationId": str(uuid4()), "siteId": "plasmodb"}
    )
    assert default_body.code_execution_enabled is True
    assert default_body.plan_execute is False
    assert default_body.plan_execute_provider is None

    opted_in = ChatRequestBody.model_validate(
        {
            "conversationId": str(uuid4()),
            "siteId": "plasmodb",
            "codeExecutionEnabled": False,
            "planExecute": True,
            "planExecuteProvider": "anthropic",
        }
    )
    assert opted_in.code_execution_enabled is False
    assert opted_in.plan_execute is True
    assert opted_in.plan_execute_provider == "anthropic"

    assert ExecutionPlan in STRATEGIST_CHECKPOINT_TYPES
    assert ExecutionPlanStep in STRATEGIST_CHECKPOINT_TYPES


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("done", [("s1", "done"), ("s2", "in_progress")]),
        ("failed", [("s1", "failed"), ("s2", "in_progress")]),
    ],
)
def test_execution_plan_step_transitions(
    status: PlanStepStatus, expected: list[tuple[str, str]]
) -> None:
    plan = ExecutionPlan.from_titles(
        plan_id="plan-1",
        goal="Find kinases",
        titles=["Search kinases", "Check results"],
    )
    assert [(s.id, s.status) for s in plan.steps] == [
        ("s1", "in_progress"),
        ("s2", "pending"),
    ]
    step_two = plan.with_step_status("s2", "in_progress")
    assert [(s.id, s.status) for s in step_two.steps] == [
        ("s1", "done"),
        ("s2", "in_progress"),
    ]
    updated = step_two.with_step_status("s1", status, note="note text")
    assert [(s.id, s.status) for s in updated.steps] == expected
    assert updated.steps[0].note == "note text"
