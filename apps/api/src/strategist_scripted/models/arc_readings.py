"""The intents an arc reads the turn's words as: a fixed one, or one the
request the thread holds decides."""

from __future__ import annotations

from typing import Any

from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.intent import IntentClassification, UserIntent
from strategist_scripted.models.arc import Reading


def stated(
    kind: str,
    label: str,
    value: str,
    *,
    hard: bool = True,
    typed: dict[str, Any] | None = None,
    quote: str = "",
) -> dict[str, Any]:
    return {
        "kind": kind,
        "label": label,
        "requestedValue": value,
        "quote": quote or value,
        "source": "user_explicit",
        "hard": hard,
        "value": typed,
    }


def intent_of(
    classification: IntentClassification, *requirements: dict[str, Any], **read: Any
) -> UserIntent:
    return UserIntent.model_validate(
        {
            "classification": classification,
            "inferredGoal": f"[mock] {classification.value}",
            **({"explicitConstraints": list(requirements)} if requirements else {}),
            **read,
        }
    )


def read_as(
    classification: IntentClassification, *requirements: dict[str, Any], **read: Any
) -> Reading:
    def reading(state: PipelineState, words: str) -> UserIntent:
        del state, words
        return intent_of(classification, *requirements, **read)

    return reading


QUESTION = read_as(IntentClassification.FOLLOW_UP_QUESTION)
NEW_REQUEST = read_as(IntentClassification.NEW_STRATEGY)
EDIT = read_as(IntentClassification.EDIT_STRATEGY)
EXTEND = read_as(IntentClassification.EXTEND_STRATEGY)
