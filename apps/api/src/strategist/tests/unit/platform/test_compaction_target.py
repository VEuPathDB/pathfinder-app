from __future__ import annotations

import pytest

from strategist.platform.model_catalog import (
    compaction_target,
    get_model_catalog,
    get_model_entry,
)
from strategist.platform.model_entry import COMPACTION_CEILING, ModelEntry


def _entry(model_id: str) -> ModelEntry:
    entry = get_model_entry(model_id)
    assert entry is not None
    return entry


@pytest.mark.parametrize(
    ("model_id", "target"),
    [
        ("openai:gpt-6-luna", 244_800),
        ("anthropic:claude-haiku-5-5", 90_000),
        ("anthropic:claude-sonnet-5-5", 400_000),
        ("mock:deterministic", 115_200),
    ],
)
def test_a_model_compacts_below_its_price_tier_and_its_window(
    model_id: str, target: int
) -> None:
    assert _entry(model_id).compaction_target == target


def test_every_entry_compacts_below_its_window() -> None:
    assert [
        entry.id
        for entry in get_model_catalog()
        if entry.compaction_target >= entry.context_size
    ] == []


def test_a_listed_model_compacts_at_its_entry_target() -> None:
    assert compaction_target("anthropic:claude-haiku-5-5") == 90_000


def test_an_unlisted_model_compacts_at_the_ceiling() -> None:
    assert compaction_target("mock:explore") == COMPACTION_CEILING == 400_000
