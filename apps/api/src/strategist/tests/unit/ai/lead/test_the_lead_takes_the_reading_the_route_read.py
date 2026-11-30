from __future__ import annotations

from uuid import uuid4

import pytest

from strategist.ai.capabilities.metering import SpendMeter
from strategist.ai.graph import _lead_reading
from strategist.ai.graph._lead_capture import LeadRunCapture
from strategist.ai.graph._lead_reading import (
    MessageNotReadError,
    _reader_input,
    read_ahead,
    read_the_words,
)
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist.ai.lead.message_reader import ReaderInput
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.message_reading import MessageReading, StatedRequest
from strategist.domain.strategy.named_taxa import SiteOrganisms
from strategist.tests._support.scripted import scripted_with
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    session_with_one_step,
    user_intent,
)

pytestmark = pytest.mark.usefixtures("recorded_site_organisms")

_MESSAGE = "Remove the step I just added"
_REFUSAL = "the reader's model did not answer"
_READ = user_intent(IntentClassification.NEW_STRATEGY, inferred_goal="kinases")


def _unread(state: PipelineState, words: str) -> UserIntent:
    pytest.fail(f"the Lead read the message again: {words!r}")


def _deps() -> LeadDeps:
    state = pipeline_state(user_prompt=_MESSAGE, user_message_id=uuid4())
    return lead_deps(state, strategy_session=session_with_one_step(step_id="step_a"))


def _held_fingerprint(deps: LeadDeps) -> str:
    return _reader_input(
        deps.state, deps.runtime.strategy_session, _MESSAGE
    ).fingerprint()


async def _read(deps: LeadDeps) -> None:
    await read_the_words(
        deps.state,
        deps,
        new_message=True,
        model_id="mock:lead",
        capture=LeadRunCapture(),
    )


def _reading_on_steps(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    seen: list[list[str]] = []

    async def reader(
        read: ReaderInput, **_kwargs: object
    ) -> tuple[MessageReading, StatedRequest]:
        seen.append([step.split(":")[0] for step in read.steps])
        return MessageReading(effect="change", wants="nothing", read_by="model"), (
            StatedRequest()
        )

    async def no_classes(site_id: str) -> dict[str, str]:
        del site_id
        return {}

    async def no_organisms(site_id: str) -> SiteOrganisms:
        del site_id
        return SiteOrganisms()

    monkeypatch.setattr(_lead_reading, "is_mock_deployment", lambda: False)
    monkeypatch.setattr(_lead_reading, "record_class_names", no_classes)
    monkeypatch.setattr(_lead_reading, "listed_organisms", no_organisms)
    monkeypatch.setattr(_lead_reading, "keyed_model", lambda model_id: model_id)
    monkeypatch.setattr(_lead_reading, "read_message", reader)
    return seen


async def _read_by_the_route(deps: LeadDeps) -> None:
    deps.state.turn_markers.read_ahead = await read_ahead(
        deps.state, deps.runtime, model_id="openai:gpt-6-luna", meter=SpendMeter()
    )


async def test_a_fold_that_changed_nothing_takes_the_early_reading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _reading_on_steps(monkeypatch)
    deps = _deps()
    await _read_by_the_route(deps)

    await _read(deps)

    assert seen == [["step_a"]]
    assert deps.intent is not None
    assert deps.intent.classification is IntentClassification.EDIT_STRATEGY


async def test_a_fold_that_changed_the_steps_reads_the_message_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _reading_on_steps(monkeypatch)
    deps = _deps()
    await _read_by_the_route(deps)
    deps.runtime.strategy_session.graph = session_with_one_step(step_id="step_b").graph

    await _read(deps)

    assert seen == [["step_a"], ["step_b"]]


async def test_a_reading_the_route_could_not_make_ends_the_lead_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_lead_reading, "scripted", scripted_with(intent=_unread))
    deps = _deps()
    deps.state.turn_markers.read_ahead = ReadAhead(
        route="build",
        fingerprint=_held_fingerprint(deps),
        refusal=_REFUSAL,
    )

    with pytest.raises(MessageNotReadError) as raised:
        await _read(deps)

    assert raised.value.refusal == _REFUSAL


async def test_a_reading_of_another_message_is_not_taken(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read: list[str] = []

    def _scripted(state: PipelineState, words: str) -> UserIntent:
        del state
        read.append(words)
        return _READ

    monkeypatch.setattr(_lead_reading, "scripted", scripted_with(intent=_scripted))
    deps = _deps()
    deps.state.turn_markers.read_ahead = ReadAhead(
        route="build",
        fingerprint=_held_fingerprint(deps),
        intent=_READ,
    )
    deps.state.user_message_id = uuid4()

    await _read(deps)

    assert read == [_MESSAGE]


def test_a_reading_holds_an_intent_or_a_refusal() -> None:
    with pytest.raises(ValueError, match="an intent or a refusal"):
        ReadAhead(route="build", fingerprint="f")
    with pytest.raises(ValueError, match="an intent or a refusal"):
        ReadAhead(route="build", fingerprint="f", intent=_READ, refusal=_REFUSAL)


def test_the_fingerprint_reads_no_site_list() -> None:
    read = ReaderInput(conversation="", strategy="Kinases: 1 steps", message=_MESSAGE)
    listed = read.model_copy(
        update={"record_classes": {"transcript": "Genes"}, "organisms": ["Pf3D7"]}
    )
    moved = read.model_copy(update={"steps": ["step_b: Text"]})

    assert (read.fingerprint() == listed.fingerprint()) is True
    assert (read.fingerprint() == moved.fingerprint()) is False
