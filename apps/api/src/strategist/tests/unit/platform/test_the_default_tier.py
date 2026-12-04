from __future__ import annotations

from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.platform.tiers import TIER_PRESETS


def test_the_default_tier_runs_every_turn_on_the_default_model() -> None:
    preset = TIER_PRESETS[STRATEGIST_ASSISTANT_ID]["openai"]["default"]

    assert {
        role: (cfg.model_id, cfg.reasoning_effort) for role, cfg in preset.roles.items()
    } == {
        "explore": ("openai:gpt-6-luna", "medium"),
    }
