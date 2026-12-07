from __future__ import annotations

from collections.abc import AsyncIterator
from typing import NoReturn

import pytest
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import UsageLimits

from strategist.ai.explore.explore_agent import ExploreAgent
from strategist.ai.explore.explore_model import LeadModelContext
from strategist.ai.graph import explore_node
from strategist.domain.follow_ups import BUILD_OPENING
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    FIRST_READING,
    GENE_TYPE_REPORT,
    ONE_READING_PROMPT,
    SECOND_READING,
    SIGNAL_PEPTIDE_REPORT,
    ExploreDoubles,
    domain_of,
    explore_state,
    install_explore_doubles,
    run_explore,
    update_of,
)
from strategist.tests._support.recorded_counts import recorded_count

_ONE_CALL = UsageLimits(request_limit=1)
_ONE_TOOL_CALL = UsageLimits(tool_calls_limit=1)
_UNAVAILABLE = "function:unavailable"
_UNAVAILABLE_MESSAGE = "the provider is unavailable"
_ERROR_STOP = (
    "I stopped this turn on an error I could not recover from; what it answered "
    "is shown beside this reply. Send the message again and I will start over "
    "from it."
)


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    return install_explore_doubles(monkeypatch)


def _unavailable(messages: list[ModelMessage], info: AgentInfo) -> NoReturn:
    del messages, info
    raise ModelAPIError(_UNAVAILABLE, _UNAVAILABLE_MESSAGE)


async def _unavailable_stream(
    messages: list[ModelMessage], info: AgentInfo
) -> AsyncIterator[str]:
    _unavailable(messages, info)
    yield ""


def _failing_model(agent: ExploreAgent, **_settings: object) -> LeadModelContext:
    model = FunctionModel(_unavailable, stream_function=_unavailable_stream)
    return LeadModelContext(
        override=agent.override(model=model),
        model_id=_UNAVAILABLE,
        reasoning_effort=None,
    )


async def test_an_explore_turn_charges_its_spend(doubles: ExploreDoubles) -> None:
    state = explore_state(EXPLORE_PROMPT, turn_total_tokens=10)
    command = await run_explore(state)

    update = update_of(command)
    usage = [c["data"]["totalTokens"] for c in doubles.of_type("data-turn-usage")]
    assert {user for user, _ in doubles.charges} == {state.user_id}
    assert (
        sum(tokens for _, tokens in doubles.charges) == update["turn_total_tokens"] - 10
    )
    assert update["turn_total_tokens"] > 10
    assert usage == sorted(usage)
    assert usage[-1] == update["turn_total_tokens"]


async def test_an_explore_turn_shows_its_model_usage_card(
    doubles: ExploreDoubles,
) -> None:
    command = await run_explore(explore_state(EXPLORE_PROMPT, turn_total_tokens=10))

    *_, card = doubles.of_type("data-lead-usage")
    assert card["id"] == "lead-usage"
    assert card["data"]["modelId"] == "mock:explore"
    assert card["data"]["tokens"] == update_of(command)["turn_total_tokens"] - 10
    assert card["data"]["costUsd"] == str(update_of(command)["turn_total_cost_usd"])


async def test_a_turn_at_its_budget_says_it_stopped(
    doubles: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "lead_usage_limits", lambda: _ONE_CALL)

    command = await run_explore(explore_state(EXPLORE_PROMPT))

    first = recorded_count(SIGNAL_PEPTIDE_REPORT)
    second = recorded_count(GENE_TYPE_REPORT)
    [reply] = doubles.replies()
    assert reply == (
        "I reached this turn's limit of 1 model call before I wrote my answer."
        f'\n\nI proposed 2 plans: "{FIRST_READING}", {first:,} genes; '
        f'"{SECOND_READING}", {second:,} genes. Each row below builds one.'
        "\n\nSay continue and I will go on from where I stopped."
    )
    assert domain_of(command).exchanges[-1].reply == reply
    assert "pending_approval" not in update_of(command)


async def test_a_stop_after_a_plan_names_it_and_offers_its_row(
    doubles: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "lead_usage_limits", lambda: _ONE_TOOL_CALL)

    await run_explore(explore_state(ONE_READING_PROMPT))

    count = recorded_count(SIGNAL_PEPTIDE_REPORT)
    [reply] = doubles.replies()
    assert reply.split("\n\n")[1] == (
        f'I proposed one plan: "{FIRST_READING}", {count:,} genes. The row below '
        "builds it."
    )
    [offer] = doubles.of_type("data-follow-ups")
    assert [(r["kind"], r["label"], r["count"]) for r in offer["data"]["rows"]] == [
        ("build", f"{BUILD_OPENING}{FIRST_READING}", count)
    ]
    assert doubles.types().index("text-delta") < doubles.types().index(
        "data-follow-ups"
    )


async def test_a_run_error_says_the_turn_stopped_on_it(
    doubles: ExploreDoubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "resolve_explore_model_context", _failing_model)

    command = await run_explore(explore_state(EXPLORE_PROMPT))

    assert [chunk["type"] for chunk in doubles.of_type("error")] == ["error"]
    assert doubles.replies() == [_ERROR_STOP]
    assert domain_of(command).exchanges[-1].reply == _ERROR_STOP
