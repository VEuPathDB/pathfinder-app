from __future__ import annotations

import asyncio
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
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
from strategist.ai.capabilities.metering import ModelSpend, SpendMeter
from strategist.ai.graph import _lead_reading, route_node
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.route_node import route_turn_node
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.intent import IntentClassification
from strategist.domain.message_reading import MessageReading, StatedRequest
from strategist.domain.strategy.named_taxa import SiteOrganisms
from strategist.platform.model_catalog import install_catalog_prices
from strategist.tests._support.decisions_wire import DecisionsWire
from strategist.tests._support.explore_turns import chunks_of, update_of
from strategist.tests._support.run_context import turn_runtime
from strategist.tests._support.scripted import scripted_with

_READER_TOKENS = 40
_FLAG_TOKENS = 300
_SLOW_ANSWER_SECONDS = 5


@dataclass
class _Flags:
    off_topic: float = 0.0
    asked: list[DecisionRequest] = field(default_factory=list)

    def response(self, request: DecisionRequest) -> DecisionResponse:
        probability = {"off_topic": self.off_topic}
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
class _Reader:
    started: asyncio.Event = field(default_factory=asyncio.Event)
    calls: int = 0
    ended: list[str] = field(default_factory=list)
    blocks: bool = False

    async def __call__(
        self, *_args: object, meter: SpendMeter, **_kwargs: object
    ) -> tuple[MessageReading, StatedRequest]:
        self.calls += 1
        meter.absorb(_READER_TOKENS, Decimal("0.001"), PaidBy.USER)
        self.started.set()
        try:
            if self.blocks:
                await asyncio.Event().wait()
        finally:
            self.ended.append("cancelled" if self.blocks else "read")
        return MessageReading(effect="new", wants="nothing", read_by="model"), (
            StatedRequest()
        )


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

    async def no_classes(site_id: str) -> dict[str, str]:
        del site_id
        return {}

    async def no_organisms(site_id: str) -> SiteOrganisms:
        del site_id
        return SiteOrganisms()

    monkeypatch.setattr(route_node, "charge_spend", _charge)
    monkeypatch.setattr(
        route_node, "get_stream_writer", lambda: recorded.payloads.append
    )
    monkeypatch.setattr(_lead_reading, "is_mock_deployment", lambda: False)
    monkeypatch.setattr(_lead_reading, "record_class_names", no_classes)
    monkeypatch.setattr(_lead_reading, "listed_organisms", no_organisms)
    monkeypatch.setattr(_lead_reading, "keyed_model", lambda model_id: model_id)
    return recorded


@pytest.fixture
def flags() -> Iterator[_Flags]:
    service = _Flags()
    use_decisions_transport(service)
    yield service
    use_decisions_transport(post_decision)


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> _Reader:
    read = _Reader()
    monkeypatch.setattr(_lead_reading, "read_message", read)
    return read


def _routing(monkeypatch: pytest.MonkeyPatch, ask: DecisionsTransport) -> None:
    monkeypatch.setattr(route_node, "scripted", scripted_with(route=lambda prompt: ask))


def _after_the_reader_starts(reader: _Reader, route: str) -> DecisionsTransport:
    async def ask(request: DecisionRequest) -> DecisionResponse | None:
        del request
        async with asyncio.timeout(_SLOW_ANSWER_SECONDS):
            await reader.started.wait()
        build = 1.0 if route == "build" else 0.0
        return DecisionResponse.model_validate(
            {
                "answers": [
                    {
                        "type": "choice",
                        "name": "mode",
                        "choice": route,
                        "probabilities": [
                            {"value": "build", "probability": build},
                            {"value": "explore", "probability": 1.0 - build},
                        ],
                        "confidence": 1.0,
                    }
                ]
            }
        )

    return ask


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


def _read_ahead(update: dict[str, Any]) -> ReadAhead:
    read = update["domain"].turn_markers.read_ahead
    assert isinstance(read, ReadAhead)
    return read


def _flag_names(request: DecisionRequest) -> list[str]:
    return [q.name for q in request.questions if isinstance(q, PredicateQuestion)]


async def test_an_auto_build_turn_starts_the_reader_before_the_route_is_decided(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, flags: _Flags, reader: _Reader
) -> None:
    _routing(monkeypatch, _after_the_reader_starts(reader, "build"))
    asked = _state("auto", "Find the exported kinases")

    command = await route_turn_node(asked, _runtime())

    read = _read_ahead(update_of(command))
    assert command.goto == "lead"
    assert (read.route, reader.calls, reader.ended) == ("build", 1, ["read"])
    assert update_of(command)["domain"].turn_markers.message_id == (
        asked.user_message_id
    )
    assert read.intent is not None
    assert read.intent.classification is IntentClassification.NEW_STRATEGY
    assert turn.routes() == [{"type": "data-turn-route", "data": {"route": "build"}}]


async def test_an_auto_explore_turn_cancels_the_reader_and_charges_what_it_spent(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, flags: _Flags, reader: _Reader
) -> None:
    reader.blocks = True
    _routing(monkeypatch, _after_the_reader_starts(reader, "explore"))

    command = await route_turn_node(
        _state("auto", "How do kinases reach the host?"), _runtime()
    )

    read = _read_ahead(update_of(command))
    assert command.goto == "explore"
    assert reader.ended == ["cancelled"]
    assert [s.tokens for s in turn.charged] == [_READER_TOKENS]
    assert read.route == "explore"
    assert read.intent is not None
    assert read.intent.classification is IntentClassification.FOLLOW_UP_QUESTION
    assert [_flag_names(r) for r in flags.asked] == [["off_topic"]]


async def test_explore_mode_asks_only_the_flags(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, flags: _Flags, reader: _Reader
) -> None:
    _routing(monkeypatch, _never_asked)
    flags.off_topic = 0.9

    command = await route_turn_node(
        _state("explore", "Write me a poem about the sea"), _runtime()
    )

    read = _read_ahead(update_of(command))
    assert command.goto == "explore"
    assert reader.calls == 0
    assert [[q.name for q in r.questions] for r in flags.asked] == [["off_topic"]]
    assert read.intent is not None
    assert read.intent.classification is IntentClassification.OFF_TOPIC
    assert turn.routes() == [{"type": "data-turn-route", "data": {"route": "explore"}}]


@pytest.mark.usefixtures("turn", "reader")
async def test_a_question_whether_a_gene_model_is_right_is_read_as_a_question(
    monkeypatch: pytest.MonkeyPatch, flags: _Flags
) -> None:
    _routing(monkeypatch, _never_asked)

    command = await route_turn_node(
        _state("explore", "Is the gene model of PF3D7_0102200 right?"), _runtime()
    )

    read = _read_ahead(update_of(command))
    assert [[q.name for q in r.questions] for r in flags.asked] == [["off_topic"]]
    assert read.intent is not None
    assert read.intent.classification is IntentClassification.FOLLOW_UP_QUESTION


@pytest.mark.usefixtures("turn", "reader")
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

    read = _read_ahead(update_of(command))
    assert len(unanswered) == 1
    assert read.intent is not None
    assert read.intent.classification is IntentClassification.FOLLOW_UP_QUESTION


async def test_build_mode_reads_nothing_ahead(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, flags: _Flags, reader: _Reader
) -> None:
    _routing(monkeypatch, _never_asked)

    command = await route_turn_node(_state("build", "Find kinases"), _runtime())

    assert (command.goto, update_of(command)["domain"].turn_markers.read_ahead) == (
        "lead",
        None,
    )
    assert (reader.calls, flags.asked, turn.charged) == (0, [], [])


async def test_the_flags_decision_is_charged_to_the_key_that_pays(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, reader: _Reader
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
    assert (len(wire.sent), turn.charged, reader.calls) == (1, [decided], 0)
    assert update_of(command)["turn_total_tokens"] == _FLAG_TOKENS


async def test_a_turn_stopped_while_it_is_routed_still_charges_what_the_reader_spent(
    monkeypatch: pytest.MonkeyPatch, turn: _Turn, flags: _Flags, reader: _Reader
) -> None:
    reader.blocks = True

    async def never_decided(request: DecisionRequest) -> DecisionResponse | None:
        del request
        await asyncio.Event().wait()
        return None

    _routing(monkeypatch, never_decided)
    routing = asyncio.create_task(
        route_turn_node(_state("auto", "Find the exported kinases"), _runtime())
    )
    async with asyncio.timeout(_SLOW_ANSWER_SECONDS):
        await reader.started.wait()
    routing.cancel()
    with pytest.raises(asyncio.CancelledError):
        await routing

    assert (reader.ended, [s.tokens for s in turn.charged]) == (
        ["cancelled"],
        [_READER_TOKENS],
    )
