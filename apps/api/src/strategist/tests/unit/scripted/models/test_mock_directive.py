"""A test message names its arc with one token; a message with none is echoed."""

from __future__ import annotations

import contextvars

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)

from strategist_scripted.models import turn_directive
from strategist_scripted.models.directive import (
    ArcDirective,
    MalformedTokenError,
    directive_of,
)
from strategist_scripted.models.registry import ARCS, UnknownArcError, arc_named


def test_a_token_names_the_arc() -> None:
    assert directive_of("Find kinases [[arc:intersect]]") == ArcDirective(
        arc="intersect"
    )


def test_a_message_with_no_token_is_the_echo() -> None:
    assert directive_of("Find 3D7 genes that do not vary much") == ArcDirective()


@pytest.mark.parametrize(
    "text",
    [
        "Find kinases [[arc:Intersect]]",
        "Find kinases [[arc:single_x]]",
        "Find kinases [[ arc:single ]]",
        "Find kinases [[arc: single]]",
        "Find kinases [[ARC:single]]",
        "Find kinases [[arc:]]",
    ],
)
def test_a_malformed_token_fails_instead_of_echoing(text: str) -> None:
    with pytest.raises(MalformedTokenError):
        directive_of(text)


def test_a_second_arc_token_fails() -> None:
    with pytest.raises(MalformedTokenError, match="intersect"):
        directive_of("[[arc:single]] then [[arc:intersect]]")


def test_the_injection_token_is_no_arc_token() -> None:
    assert directive_of("[[strategist-injection-test]]") == ArcDirective()


def test_an_arc_the_registry_does_not_hold_fails_loudly() -> None:
    with pytest.raises(UnknownArcError, match="intersekt"):
        arc_named("intersekt")


def test_the_registry_holds_every_named_arc() -> None:
    assert sorted(ARCS) == sorted(
        [
            "echo",
            "off-topic",
            "explore",
            "explore-no-reading",
            "explore-one-reading",
            "explore-onto",
            "single-build",
            "single-signal",
            "single-row",
            "single-replace",
            "remember",
            "ask-account",
            "read-loop",
            "single-export",
            "explore-export",
        ]
    )


def test_a_resumed_run_reads_the_token_of_its_newest_message() -> None:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content="Build it [[arc:single-build]]")]),
        ModelRequest(parts=[UserPromptPart(content="Then [[arc:single-row]]")]),
    ]

    found = contextvars.Context().run(turn_directive, history)

    assert found == ArcDirective(arc="single-row")


def test_an_earlier_turns_token_does_not_stand_for_a_new_turn() -> None:
    history: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content="Build it [[arc:single-build]]")]),
        ModelResponse(parts=[TextPart(content="Built.")]),
        ModelRequest(parts=[UserPromptPart(content="Keep the first row")]),
    ]

    found = contextvars.Context().run(turn_directive, history)

    assert found == ArcDirective()
