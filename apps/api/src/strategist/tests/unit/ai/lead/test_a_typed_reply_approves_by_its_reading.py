from __future__ import annotations

import pytest
from veupathdb_mcp.catalog import (
    DecisionRequest,
    DecisionResponse,
    PredicateAnswer,
    RefusalAnswer,
)

from strategist.ai.lead import approval_reader
from strategist.ai.lead.approval_reader import APPROVAL_QUESTION, approves
from strategist.platform.errors import OwnKeyRequiredError
from strategist.tests._support.scripted import scripted_with
from strategist.tests.unit.ai.lead.conftest import pipeline_state
from strategist_scripted.models.approval import scripted_approval


def _asking(
    monkeypatch: pytest.MonkeyPatch, response: DecisionResponse | None
) -> list[DecisionRequest]:
    asked: list[DecisionRequest] = []

    async def ask(request: DecisionRequest) -> DecisionResponse | None:
        asked.append(request)
        return response

    monkeypatch.setattr(
        approval_reader, "scripted", scripted_with(approval=lambda words: ask)
    )
    return asked


def _predicate(probability: float) -> DecisionResponse:
    return DecisionResponse(
        answers=[
            PredicateAnswer(
                type="predicate", name=APPROVAL_QUESTION, probability=probability
            )
        ]
    )


@pytest.mark.parametrize(("probability", "approved"), [(0.9, True), (0.2, False)])
async def test_the_reading_decides_whether_a_reply_approves(
    monkeypatch: pytest.MonkeyPatch, probability: float, approved: bool
) -> None:
    asked = _asking(monkeypatch, _predicate(probability))

    assert await approves(pipeline_state(), "Sure, run it.") is approved
    assert [q.name for q in asked[0].questions] == [APPROVAL_QUESTION]
    assert asked[0].input.endswith("## The researcher's latest message\nSure, run it.")


@pytest.mark.parametrize(
    "response",
    [
        None,
        DecisionResponse(
            answers=[RefusalAnswer(type="refusal", name=APPROVAL_QUESTION)]
        ),
    ],
)
async def test_an_unanswered_reading_is_no_approval(
    monkeypatch: pytest.MonkeyPatch, response: DecisionResponse | None
) -> None:
    _asking(monkeypatch, response)

    assert await approves(pipeline_state(), "yes") is False


async def test_a_refused_key_is_no_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    refused = OwnKeyRequiredError(model_name="GPT-6 Luna", provider_name="OpenAI")

    async def ask(request: DecisionRequest) -> DecisionResponse | None:
        raise refused

    monkeypatch.setattr(
        approval_reader, "scripted", scripted_with(approval=lambda words: ask)
    )

    assert await approves(pipeline_state(), "yes") is False


async def test_an_empty_reply_is_no_approval_and_asks_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = _asking(monkeypatch, _predicate(1.0))

    assert (await approves(pipeline_state(), ""), asked) == (False, [])


@pytest.mark.parametrize(
    ("words", "probability"),
    [("yes [[arc:assent]]", 1.0), ("yes", 0.0), ("yes [[arc:single]]", 0.0)],
)
async def test_the_scripted_deployment_approves_the_assent_arc(
    words: str, probability: float
) -> None:
    response = await scripted_approval(words)(
        approval_reader.approval_request(words, conversation="")
    )

    assert response == _predicate(probability)
