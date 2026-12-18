"""Unit tests for post-reply follow-up prompt generation rules."""

from __future__ import annotations

from strategist.ai.single.follow_up_generator import _FOLLOW_UP_INSTRUCTIONS


def test_follow_up_instructions_forbid_turning_caveats_into_prompts() -> None:
    """Disclaimers and missing-capability caveats must not become clickable chips."""
    text = " ".join(_FOLLOW_UP_INSTRUCTIONS.split())

    assert "Never turn limitation caveats or disclaimers" in text
    assert "doable next step" in text
