"""The mock reads a turn's words as the intent its arc states."""

from __future__ import annotations

import pytest

from strategist.ai.lead.intent import IntentClassification
from strategist.domain.exchanges import Exchange
from strategist.tests.unit.ai.lead.conftest import pipeline_state
from strategist_scripted.models.reading import scripted_intent

QUESTION = IntentClassification.FOLLOW_UP_QUESTION


def _read(arc: str) -> IntentClassification:
    text = f"Do it [[arc:{arc}]]"
    state = pipeline_state("plasmodb", user_prompt=text)
    return scripted_intent(state, text).classification


@pytest.mark.parametrize(
    "arc",
    ["explore", "explore-one-reading", "single-build", "single-row", "echo"],
)
def test_an_arc_reads_as_a_question(arc: str) -> None:
    assert _read(arc) is QUESTION


def test_the_off_topic_arc_reads_as_off_topic() -> None:
    assert _read("off-topic") is IntentClassification.OFF_TOPIC


def test_a_message_with_no_token_reads_the_newest_earlier_arc() -> None:
    state = pipeline_state("plasmodb", user_prompt="And now?")
    state.domain.exchanges = [
        Exchange(said="Build it [[arc:single-build]]"),
        Exchange(said="Write me a poem [[arc:off-topic]]"),
        Exchange(said="Thanks"),
    ]

    assert (
        scripted_intent(state, "And now?").classification
        is IntentClassification.OFF_TOPIC
    )


def test_a_message_with_no_token_on_a_new_thread_reads_as_a_question() -> None:
    state = pipeline_state("plasmodb", user_prompt="Hello")

    assert scripted_intent(state, "Hello").classification is QUESTION
