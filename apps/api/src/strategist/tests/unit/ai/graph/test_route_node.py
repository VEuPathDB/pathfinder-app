from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, NoReturn
from uuid import UUID, uuid4

import pytest
from assistant_core.graph.turn_state import DurableTaskResult
from assistant_core.platform.types import PaidBy
from assistant_core.quota import QuotaStatus
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb_mcp.catalog import post_decision, use_decisions_transport

from strategist.ai.capabilities import decisions_spend
from strategist.ai.capabilities.decisions_spend import send_decision
from strategist.ai.graph import route_node
from strategist.ai.graph.route_node import parked_route, route_turn_node
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.follow_ups import (
    BUILD_OPENING,
    ClickedRow,
    FollowUpRow,
    FollowUpRows,
)
from strategist.domain.modes import EXPLORE_PHASE
from strategist.domain.provider_keys import KeyRefusal, ProviderKeyring
from strategist.platform.config import get_settings
from strategist.platform.errors import (
    OwnKeyRequiredError,
    ProviderKeyError,
    ProviderKeyRefusedError,
    ProviderNotConfiguredError,
)
from strategist.platform.model_catalog import install_catalog_prices
from strategist.platform.model_keys import attach_keyring
from strategist.tests._support.decisions_wire import DecisionsWire, recorded_decision
from strategist.tests._support.explore_turns import update_of
from strategist.tests.unit.ai.graph._route_turns import (
    RouteTurn,
    answer,
    approval,
    durable,
    refusing_decisions,
    runtime,
    state,
    turn,
)

__all__ = ["refusing_decisions", "turn"]

RECORDED = recorded_decision("interpro_pick.json")
RECORDED_INPUT_TOKENS = 711
DEPLOYMENT_KEY = "sk-deployment-route-key"
RESEARCHER_KEY = "sk-researcher-route-key"
TASK = uuid4()
MESSAGE = UUID(int=11)
UNREADABLE = OperationalError("SELECT used_usd", {}, ConnectionRefusedError())
SPENT = QuotaStatus(
    used_usd=Decimal("2.000000"),
    limit_usd=Decimal("2.0"),
    total_tokens=900,
    percent=1.0,
    resets_at=datetime(2026, 11, 1, tzinfo=UTC),
)


@dataclass
class _Budget:
    spent: QuotaStatus | None = None
    read_for: list[UUID] = field(default_factory=list)


@pytest.fixture
def live_deployment(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Budget]:
    install_catalog_prices()
    settings = get_settings()
    monkeypatch.setattr(settings, "strategist_chat_provider", "default")
    monkeypatch.setattr(settings, "openai_api_key", DEPLOYMENT_KEY)
    budget = _Budget()

    async def _spent(session: AsyncSession, user_id: UUID) -> QuotaStatus | None:
        del session
        budget.read_for.append(user_id)
        return budget.spent

    async def _flags(*_args: object) -> bool:
        return False

    monkeypatch.setattr(route_node, "spent_deployment_budget", _spent)
    monkeypatch.setattr(route_node, "read_off_topic", _flags)
    use_decisions_transport(send_decision)
    yield budget
    use_decisions_transport(post_decision)


def _routed_build() -> dict[str, Any]:
    return {
        **RECORDED["response"],
        "answers": [
            {
                "type": "choice",
                "name": "mode",
                "choice": "build",
                "probabilities": [
                    {"value": "build", "probability": 0.9},
                    {"value": "explore", "probability": 0.1},
                ],
                "confidence": 0.9,
            }
        ],
    }


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_build_mode_never_asks_the_router() -> None:
    assert (await route_turn_node(state("build", "m"), runtime())).goto == "single"


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_explore_mode_never_asks_the_router() -> None:
    assert (await route_turn_node(state("explore", "m"), runtime())).goto == "explore"


@pytest.mark.usefixtures("turn")
async def test_auto_asks_the_router_of_the_mock_deployment() -> None:
    talk = await route_turn_node(
        state("auto", "Talk it through [[arc:explore]]"), runtime()
    )
    build = await route_turn_node(
        state("auto", "Build it [[arc:single-build]]"), runtime()
    )
    assert [talk.goto, build.goto] == ["explore", "single"]


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_an_empty_message_in_auto_is_build() -> None:
    assert (await route_turn_node(state("auto", ""), runtime())).goto == "single"


@pytest.mark.usefixtures("turn", "refusing_decisions")
async def test_a_completion_turn_returns_to_the_agent_that_parked() -> None:
    finished = state(
        "build",
        pending_durable_call=durable(phase=EXPLORE_PHASE, task=TASK),
        durable_result=DurableTaskResult(task_id=TASK, status="success"),
    )
    assert (await route_turn_node(finished, runtime())).goto == "explore"


def _clicked(mode: str, row: FollowUpRow) -> PipelineState:
    return state(
        mode,
        row.label,
        user_message_id=MESSAGE,
        clicked_row=ClickedRow(row_id=row.id, message_id=MESSAGE),
        domain=StrategyDomainState(follow_ups=FollowUpRows().replaced_by([row])),
    )


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_clicked_question_row_asks_explore_in_any_mode(
    turn: RouteTurn,
) -> None:
    row = FollowUpRow(id="r1", label="Which stage expresses them?", kind="ask")

    command = await route_turn_node(_clicked("build", row), runtime())

    update = update_of(command)
    assert (command.goto, update["mode"], update["clicked_row"]) == (
        "explore",
        "explore",
        None,
    )
    assert update["domain"].follow_ups.rows == ()
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_clicked_build_row_is_applied_before_build(turn: RouteTurn) -> None:
    row = FollowUpRow(
        id="r1", label=f"{BUILD_OPENING}Kinases", kind="build", reading="Kinases"
    )

    command = await route_turn_node(_clicked("explore", row), runtime())

    assert (command.goto, update_of(command)["mode"]) == ("apply_row", "build")
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "build"}}]


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_click_on_a_row_no_longer_offered_routes_as_a_typed_message(
    turn: RouteTurn,
) -> None:
    gone = FollowUpRow(id="r9", label="Which stage expresses them?", kind="ask")
    clicked = _clicked("explore", gone).model_copy(
        update={"domain": StrategyDomainState()}
    )

    command = await route_turn_node(clicked, runtime())

    update = update_of(command)
    assert (command.goto, update["mode"], update["clicked_row"]) == (
        "explore",
        "explore",
        None,
    )
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


@pytest.mark.usefixtures("turn")
@pytest.mark.parametrize(
    ("mode", "label", "routed"),
    [
        ("build", "Narrow to secreted genes", "single"),
        ("auto", "Talk it through [[arc:explore]]", "explore"),
        ("auto", "Build it [[arc:single-build]]", "single"),
    ],
)
async def test_a_gone_row_routes_by_the_threads_mode(
    mode: str, label: str, routed: str
) -> None:
    gone = FollowUpRow(
        id="r9",
        label=label,
        kind="remove_step",
        target_step_id="a",
        action_words="Drop a",
        target_revision="rev-a",
    )
    clicked = _clicked(mode, gone).model_copy(update={"domain": StrategyDomainState()})

    command = await route_turn_node(clicked, runtime())

    assert (command.goto, update_of(command)["clicked_row"]) == (routed, None)


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_typed_message_over_a_single_agent_card_goes_to_it(
    turn: RouteTurn,
) -> None:
    card = approval(phase="single", tool_name="consult_user")
    typed = state("explore", "Something else", pending_approval=card)
    command = await route_turn_node(typed, runtime())
    assert (command.goto, update_of(command), turn.chunks()) == (
        "single",
        {"mode": "build"},
        [],
    )


@pytest.mark.usefixtures("refusing_decisions")
async def test_an_answered_explore_card_resumes_explore(turn: RouteTurn) -> None:
    card = approval(phase=EXPLORE_PHASE)
    answered = state("build", pending_approval=card, approval_responses=answer(card))
    command = await route_turn_node(answered, runtime())
    assert (command.goto, update_of(command), turn.chunks()) == (
        "explore",
        {"mode": "explore"},
        [],
    )


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_typed_message_over_an_explore_card_follows_build_mode(
    turn: RouteTurn,
) -> None:
    typed = state(
        "build", "Something else", pending_approval=approval(phase=EXPLORE_PHASE)
    )
    command = await route_turn_node(typed, runtime())
    assert (command.goto, update_of(command)["pending_approval"]) == ("single", None)
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "build"}}]


@pytest.mark.usefixtures("refusing_decisions")
async def test_a_typed_message_over_an_explore_card_follows_explore_mode(
    turn: RouteTurn,
) -> None:
    typed = state(
        "explore", "Something else", pending_approval=approval(phase=EXPLORE_PHASE)
    )
    command = await route_turn_node(typed, runtime())
    assert (command.goto, update_of(command)["pending_approval"]) == (
        "explore",
        None,
    )
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


@pytest.mark.usefixtures("turn")
async def test_a_typed_message_over_an_explore_card_in_auto_asks_the_router() -> None:
    typed = state(
        "auto",
        "Build it [[arc:single-build]]",
        pending_approval=approval(phase=EXPLORE_PHASE),
    )
    command = await route_turn_node(typed, runtime())
    assert (command.goto, update_of(command)["pending_approval"]) == ("single", None)


def test_a_task_still_running_parks_no_route() -> None:
    running = state(
        "auto", "m", pending_durable_call=durable(phase="single", task=TASK)
    )
    assert [parked_route(running)] == [None]


async def test_the_route_is_the_turns_mode_and_its_part(turn: RouteTurn) -> None:
    command = await route_turn_node(state("explore", "m"), runtime())
    assert update_of(command)["mode"] == "explore"
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


async def test_a_resume_writes_no_route_part(turn: RouteTurn) -> None:
    card = approval(phase="single")
    command = await route_turn_node(
        state("auto", pending_approval=card, approval_responses=answer(card)),
        runtime(),
    )
    assert (update_of(command)["mode"], turn.chunks()) == ("build", [])


async def test_the_router_runs_on_the_deployments_key_and_is_charged(
    turn: RouteTurn, live_deployment: _Budget
) -> None:
    wire = DecisionsWire(_routed_build())
    asked = state("auto", "Count the genes with a signal peptide", turn_total_tokens=0)
    keyring = ProviderKeyring(active={"openai": SecretStr(RESEARCHER_KEY)})
    with attach_keyring(keyring, build=wire.build):
        command = await route_turn_node(asked, runtime())
    update = update_of(command)
    assert command.goto == "single"
    assert [auth for _, auth, _ in wire.sent] == [f"Bearer {DEPLOYMENT_KEY}"]
    assert update["turn_total_tokens"] == RECORDED_INPUT_TOKENS
    assert [
        (user, [(s.tokens, s.paid_by) for s in spent]) for user, spent in turn.charged
    ] == [(asked.user_id, [(RECORDED_INPUT_TOKENS, PaidBy.DEPLOYMENT)])]
    assert turn.chunks()[-1]["type"] == "data-turn-usage"
    assert live_deployment.read_for == [asked.user_id]


async def test_a_spent_monthly_allowance_explores_without_asking(
    turn: RouteTurn, live_deployment: _Budget
) -> None:
    live_deployment.spent = SPENT
    wire = DecisionsWire(_routed_build())
    asked = state("auto", "Count the genes with a signal peptide")
    with attach_keyring(ProviderKeyring(), build=wire.build):
        command = await route_turn_node(asked, runtime())
    assert (command.goto, wire.sent) == ("explore", [])
    assert [s for _, spent in turn.charged for s in spent] == []
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "explore"}}]
    assert live_deployment.read_for == [asked.user_id]


@pytest.mark.usefixtures("live_deployment")
async def test_a_deployment_with_no_openai_key_explores_without_asking(
    turn: RouteTurn, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "openai_api_key", "")
    wire = DecisionsWire(_routed_build())
    keyring = ProviderKeyring(active={"openai": SecretStr(RESEARCHER_KEY)})
    with attach_keyring(keyring, build=wire.build):
        command = await route_turn_node(state("auto", "Count the genes"), runtime())
    assert (command.goto, wire.sent) == ("explore", [])
    assert [s for _, spent in turn.charged for s in spent] == []


@pytest.mark.parametrize(
    "refusal",
    [
        OwnKeyRequiredError("GPT-6 Luna", "OpenAI"),
        ProviderNotConfiguredError("OpenAI"),
        ProviderKeyRefusedError("OpenAI", KeyRefusal.INVALID),
    ],
)
@pytest.mark.usefixtures("live_deployment")
async def test_a_key_refusal_on_the_router_call_explores(
    turn: RouteTurn, monkeypatch: pytest.MonkeyPatch, refusal: ProviderKeyError
) -> None:
    def _refuse(model_id: str) -> NoReturn:
        del model_id
        raise refusal

    monkeypatch.setattr(decisions_spend, "deployment_provider", _refuse)
    wire = DecisionsWire(_routed_build())
    with attach_keyring(ProviderKeyring(), build=wire.build):
        command = await route_turn_node(state("auto", "Count the genes"), runtime())
    assert (command.goto, wire.sent) == ("explore", [])
    assert turn.chunks() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


@pytest.mark.usefixtures("turn", "live_deployment")
async def test_a_database_error_reading_the_allowance_fails_the_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _unreadable(session: AsyncSession, user_id: UUID) -> QuotaStatus | None:
        del session, user_id
        raise UNREADABLE

    monkeypatch.setattr(route_node, "spent_deployment_budget", _unreadable)
    with pytest.raises(OperationalError) as raised:
        await route_turn_node(state("auto", "Count the genes"), runtime())
    assert raised.value is UNREADABLE
