"""Unit tests for deterministic reply checks."""

from __future__ import annotations

from strategist.evals.reply_checks import (
    acknowledges_empty_result,
    exact_answer_count_differences,
    reply_root_count_differences,
)


def test_acknowledges_empty_result_accepts_zero_or_empty_phrases() -> None:
    assert acknowledges_empty_result("The search returned 0 genes.", "") is True
    assert acknowledges_empty_result("No matching genes were found.", "") is True
    assert acknowledges_empty_result("Built the strategy.", "") is False
    assert acknowledges_empty_result("", "Root step: 0 genes") is True


def test_reply_root_count_differences_rejects_silent_or_wrong_count() -> None:
    silent = reply_root_count_differences(
        reply_text="   ",
        facts_text="",
        root_count=116,
        built_strategy=True,
    )
    wrong = reply_root_count_differences(
        reply_text="The strategy returned 42 genes.",
        facts_text="",
        root_count=116,
        built_strategy=True,
    )
    right = reply_root_count_differences(
        reply_text="Found 1,116 genes matching both criteria.",
        facts_text="",
        root_count=1116,
        built_strategy=True,
    )
    assert [(d.field, d.actual) for d in silent] == [
        ("replyStatesRootCount", "(empty reply)")
    ]
    assert [(d.field, d.expected) for d in wrong] == [("replyStatesRootCount", "116")]
    assert right == []


def test_exact_answer_count_differences_checks_non_build_answers() -> None:
    wrong = exact_answer_count_differences(
        reply_text="There are about 5,000 protein-coding genes.",
        facts_text="",
        expected_count=5720,
    )
    right = exact_answer_count_differences(
        reply_text="There are 5,720 protein-coding genes.",
        facts_text="",
        expected_count=5720,
    )
    assert [(d.field, d.expected) for d in wrong] == [("exactAnswerCount", "5720")]
    assert right == []
