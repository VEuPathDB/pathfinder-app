from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import cast

from assistant_core.models.capture import maybe_wrap_model
from assistant_core.models.settings import build_model_settings
from assistant_core.platform.types import ReasoningEffort
from pydantic_ai.settings import ModelSettings

from strategist.ai.scripted import scripted
from strategist.ai.single.code_execution import with_code_execution_settings
from strategist.ai.single.shared_pins import EXPLORE_MODEL, ExploreAgent
from strategist.platform.config import get_settings
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.platform.model_keys import is_mock_deployment, keyed_model
from strategist.platform.tiers import EXPLORE_ROLE, deployment_role_config, tier_model


@dataclass(frozen=True)
class LeadModelContext:
    override: AbstractContextManager[None]
    model_id: str
    reasoning_effort: ReasoningEffort | None


def resolve_explore_model_context(
    agent: ExploreAgent,
    *,
    model_override: str | None,
    reasoning_effort: ReasoningEffort | None,
    code_execution_enabled: bool = True,
) -> LeadModelContext:
    if is_mock_deployment():
        return LeadModelContext(
            override=agent.override(model=scripted().model()),
            model_id="mock:explore",
            reasoning_effort=None,
        )
    settings = get_settings()
    tier_cfg = deployment_role_config(STRATEGIST_ASSISTANT_ID, EXPLORE_ROLE)
    model_id = model_override or tier_model(
        STRATEGIST_ASSISTANT_ID,
        settings.default_provider,
        settings.default_tier,
        EXPLORE_ROLE,
        compile_time=EXPLORE_MODEL,
    )
    effort = reasoning_effort or (
        tier_cfg.reasoning_effort if tier_cfg is not None else None
    )
    model_settings = with_code_execution_settings(
        model_id,
        build_model_settings(model_id, thinking=effort),
        enabled=code_execution_enabled,
    )
    if model_id.startswith("openai:"):
        merged: dict[str, object] = dict(model_settings)
        merged["openai_prompt_cache_key"] = "strategist-single"
        model_settings = cast("ModelSettings", merged)
    return LeadModelContext(
        override=agent.override(
            model=maybe_wrap_model(keyed_model(model_id), EXPLORE_ROLE),
            model_settings=model_settings,
        ),
        model_id=model_id,
        reasoning_effort=effort,
    )
