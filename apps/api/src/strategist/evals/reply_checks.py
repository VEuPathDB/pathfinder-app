"""Deterministic checks on what an eval turn's reply and facts part state."""

from __future__ import annotations

import re

from strategist.evals.difference import CaseDifference
from strategist.evals.phrases import shown, states_count

_EMPTY_PHRASE = re.compile(
    r"\b(?:no genes|no records|no matching|zero genes|zero records|empty result|"
    r"0 results|none found)\b",
    re.IGNORECASE,
)


def acknowledges_empty_result(reply_text: str, facts_text: str) -> bool:
    """Whether the shown text states that the strategy returned zero records."""
    text = shown(facts_text, reply_text)
    if not text.strip():
        return False
    return states_count(text, 0) or _EMPTY_PHRASE.search(text) is not None


def reply_root_count_differences(
    *,
    reply_text: str,
    facts_text: str,
    root_count: int | None,
    built_strategy: bool,
) -> list[CaseDifference]:
    """Require a non-empty reply that states the built strategy's root count."""
    if not built_strategy or root_count is None:
        return []
    if not reply_text.strip():
        return [
            CaseDifference(
                field="replyStatesRootCount",
                expected=f"non-empty reply stating {root_count}",
                actual="(empty reply)",
            )
        ]
    text = shown(facts_text, reply_text)
    if states_count(text, root_count):
        return []
    return [
        CaseDifference(
            field="replyStatesRootCount",
            expected=str(root_count),
            actual=reply_text[:200],
        )
    ]


def exact_answer_count_differences(
    *,
    reply_text: str,
    facts_text: str,
    expected_count: int | None,
) -> list[CaseDifference]:
    """Require an answer-only case to state the exact expected count."""
    if expected_count is None:
        return []
    if not reply_text.strip():
        return [
            CaseDifference(
                field="exactAnswerCount",
                expected=str(expected_count),
                actual="(empty reply)",
            )
        ]
    text = shown(facts_text, reply_text)
    if states_count(text, expected_count):
        return []
    return [
        CaseDifference(
            field="exactAnswerCount",
            expected=str(expected_count),
            actual=reply_text[:200],
        )
    ]


def reply_outcome_differences(
    *,
    reply_states_root_count: bool,
    exact_answer_count: int | None,
    reply_text: str,
    facts_text: str,
    root_count: int | None,
    built_strategy: bool,
) -> list[CaseDifference]:
    """Run all deterministic reply checks configured on a case."""
    root_diffs = (
        reply_root_count_differences(
            reply_text=reply_text,
            facts_text=facts_text,
            root_count=root_count,
            built_strategy=built_strategy,
        )
        if reply_states_root_count
        else []
    )
    answer_diffs = exact_answer_count_differences(
        reply_text=reply_text,
        facts_text=facts_text,
        expected_count=exact_answer_count,
    )
    return [*root_diffs, *answer_diffs]


__all__ = [
    "acknowledges_empty_result",
    "exact_answer_count_differences",
    "reply_outcome_differences",
    "reply_root_count_differences",
]
