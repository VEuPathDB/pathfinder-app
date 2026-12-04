"""The rules of the turn contract that read no prose decide a reply before its
prose is written, and deciding charges nothing."""

from __future__ import annotations

from strategist.ai.lead.turn_contract import (
    LeadResponse,
)


def test_the_reply_is_the_last_field_of_the_answer() -> None:
    assert list(LeadResponse.model_json_schema(by_alias=True)["properties"])[-1] == (
        "prose"
    )
