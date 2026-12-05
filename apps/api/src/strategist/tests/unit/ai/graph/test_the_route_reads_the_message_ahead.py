from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, NoReturn
from uuid import UUID, uuid4

import pytest
from assistant_core.platform.types import PaidBy
from langgraph.runtime import Runtime
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    DecisionsTransport,
    DecisionUsage,
    PredicateQuestion,
    post_decision,
    use_decisions_transport,
)

from strategist.ai.capabilities import decisions_spend
from strategist.ai.capabilities.decisions_spend import decision_cost, send_decision
from strategist.ai.capabilities.metering import ModelSpend
from strategist.ai.graph import off_topic, route_node
from strategist.ai.graph.route_node import route_turn_node
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.platform.model_catalog import install_catalog_prices
from strategist.tests._support.decisions_wire import DecisionsWire
from strategist.tests._support.explore_turns import chunks_of, update_of
from strategist.tests._support.run_context import turn_runtime
from strategist.tests._support.scripted import scripted_with

_FLAG_TOKENS = 300


@dataclass
class _Flags:
    off_topic: float = 0.0
    asked: list[DecisionRequest] = field(default_factory=list)

    def response(self, request: DecisionRequest) -> DecisionResponse:
        probability = {"off_topic": self.off_topic, "remember": 0.0}
        return DecisionResponse.model_validate(
            {
                "answers": [
                    {
                        "type": "predicate",
                        "name": q.name,
                        "probability": probability[q.name],
                    }
                    for q in request.questions
                ],
                "usage": {"input_tokens": _FLAG_TOKENS},
            }
        )

    async def __call__(self, request: DecisionRequest) -> DecisionResponse | None:
        self.asked.append(request)
        return self.response(request)


@dataclass
class _Turn:
    payloads: list[object] = field(default_factory=list)
    charged: list[ModelSpend] = field(default_factory=list)

    def routes(self) -> list[dict[str, Any]]:
        return [c for c in chunks_of(self.payloads) if c["type"] == "data-turn-route"]


@pytest.fixture
def turn(monkeypatch: pytest.MonkeyPatch) -> _Turn:
    recorded = _Turn()

    async def _charge(
        session_factory: object, *, user_id: UUID, spent: Sequence[ModelSpend]
    ) -> None:
        del session_factory, user_id
        recorded.charged.extend(spent)

    monkeypatch.setattr(route_node, "charge_spend", _charge)
    monkeypatch.setattr(
        route_node, "get_stream_writer", lambda: recorded.payloads.append
    )
    monkeypatch.setattr(off_topic, "is_mock_deployment", lambda: False)
    return recorded


@pytest.fixture
def flags() -> Iterator[_Flags]:
    service = _Flags()
    use_decisions_transport(service)
    yield service
    use_decisions_transport(post_decision)


def _routing(monkeypatch: pytest.MonkeyPatch, ask: DecisionsTransport) -> None:
    monkeypatch.setattr(route_node, "scripted", scripted_with(route=lambda prompt: ask))


def _never_asked(request: DecisionRequest) -> NoReturn:
    pytest.fail(f"the router was asked: {request.input[-80:]!r}")


def _state(mode: str, prompt: str) -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode=mode,
        user_prompt=prompt,
        user_message_id=uuid4(),
    )


def _runtime() -> Runtime[Context]:
    return Runtime(context=turn_runtime(db_session_factory=AsyncSession))


def _off_topic(update: dict[str, object]) -> bool:
    domain = update["domain"]
    assert isinstance(domain, StrategyDomainState)
    return domain.turn_markers.off_topic


async def test_explore_mode_asks_only_the_flags(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, flags: _Flags
) -> None:
    _routing(monkeypatch, _never_asked)
    flags.off_topic = 0.9

    command = await route_turn_node(
        _state("explore", "Write me a poem about the sea"), _runtime()
    )

    assert command.goto == "explore"
    assert [[q.name for q in r.questions] for r in flags.asked] == [
        ["off_topic", "remember"]
    ]
    assert _off_topic(update_of(command)) is True
    assert turn.routes() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


@pytest.mark.usefixtures("turn")
async def test_a_question_whether_a_gene_model_is_right_is_read_as_a_question(
    monkeypatch: pytest.MonkeyPatch, flags: _Flags
) -> None:
    _routing(monkeypatch, _never_asked)

    command = await route_turn_node(
        _state("explore", "Is the gene model of PF3D7_0102200 right?"), _runtime()
    )

    assert [[q.name for q in r.questions] for r in flags.asked] == [
        ["off_topic", "remember"]
    ]
    assert _off_topic(update_of(command)) is False


@pytest.mark.usefixtures("turn")
async def test_flags_the_service_did_not_answer_flag_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _routing(monkeypatch, _never_asked)
    unanswered: list[DecisionRequest] = []

    async def silent(request: DecisionRequest) -> DecisionResponse | None:
        unanswered.append(request)
        return None

    use_decisions_transport(silent)
    try:
        command = await route_turn_node(
            _state("explore", "Write me a poem about the sea"), _runtime()
        )
    finally:
        use_decisions_transport(post_decision)

    assert len(unanswered) == 1
    assert _off_topic(update_of(command)) is False


async def test_the_flags_decision_is_charged_to_the_key_that_pays(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn
) -> None:
    install_catalog_prices()
    _routing(monkeypatch, _never_asked)
    answered = _Flags().response(
        DecisionRequest(
            input="",
            questions=[
                PredicateQuestion(name="off_topic", instructions="o"),
            ],
        )
    )
    wire = DecisionsWire(answered.model_dump(mode="json"))
    monkeypatch.setattr(
        decisions_spend,
        "keyed_provider",
        lambda model: (wire.build("openai", SecretStr("sk-test")), PaidBy.USER),
    )
    use_decisions_transport(send_decision)
    try:
        command = await route_turn_node(
            _state("explore", "Which kinases are exported?"), _runtime()
        )
    finally:
        use_decisions_transport(post_decision)

    decided = ModelSpend(
        tokens=_FLAG_TOKENS,
        cost_usd=decision_cost(DecisionUsage(input_tokens=_FLAG_TOKENS)),
        paid_by=PaidBy.USER,
    )
    assert (len(wire.sent), turn.charged) == (1, [decided])
    assert update_of(command)["turn_total_tokens"] == _FLAG_TOKENS
