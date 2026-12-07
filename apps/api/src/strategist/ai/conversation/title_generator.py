"""Conversation-title generation using the run's pinned model, else the provider's smallest model.

The title names the thread in the sidebar. It runs beside the turn, and the
turn runner writes it as `data-conversation-title`, the last chunk before
`finish`.
"""

from __future__ import annotations

import re
from uuid import UUID

import httpx
from assistant_core.models.settings import build_model_settings
from assistant_core.platform.db import async_session_factory
from assistant_core.platform.types import ModelProvider
from assistant_core.spec import MockModelFactory
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.usage import UsageLimits

from strategist.ai.capabilities.metering import (
    SpendMeter,
    charge_spend,
    spent_allowance,
)
from strategist.platform.config import get_settings
from strategist.platform.errors import ProviderKeyError
from strategist.platform.model_catalog import get_smallest_model
from strategist.platform.model_keys import is_mock_deployment, keyed_model
from strategist.platform.pinned_model import pinned_model

MAX_TITLE_WORDS = 7
MAX_TITLE_CHARS = 60
_MIN_QUOTED_LEN = 2

_TITLE_INSTRUCTIONS = (
    "You produce conversation titles. Respond with ONLY the title, no "
    "quotes, no punctuation, no leading dash, no trailing period, no "
    "wrapping characters. Use Title Case. Use at most 7 words. Summarize "
    "the subject of the user's request, not the request itself. Examples:\n"
    "  User: Find genes in P. falciparum upregulated in liver stage\n"
    "  Title: Plasmodium Liver Stage Upregulated Genes\n"
    "  User: show me how toxo genes respond to IFN-gamma\n"
    "  Title: Toxoplasma Genes Under IFN-Gamma"
)

_TITLE_USAGE_LIMITS = UsageLimits(
    request_limit=1,
    total_tokens_limit=500,
)


def _fallback_title(user_message: str) -> str:
    """Produce a deterministic fallback when model generation fails.

    Takes the first `MAX_TITLE_CHARS` characters of the user message, stripped
    of whitespace. Better than showing "Untitled" in the sidebar.
    """
    cleaned = re.sub(r"\s+", " ", user_message.strip())
    if not cleaned:
        return "New conversation"
    if len(cleaned) <= MAX_TITLE_CHARS:
        return cleaned
    return cleaned[: MAX_TITLE_CHARS - 3].rstrip() + "..."


def _trim_title(raw: str) -> str:
    """Normalize a model-produced title to our formatting rules.

    - Strip surrounding whitespace and matched outer quote characters.
    - Drop any trailing punctuation.
    - Collapse internal whitespace runs to single spaces.
    - Truncate to `MAX_TITLE_WORDS` words.
    - Truncate to `MAX_TITLE_CHARS` characters with an ellipsis suffix.
    """
    title = raw.strip()
    # Strip outer matching quotes/backticks/angle brackets (a few iterations
    # in case the model nested them).
    for _ in range(3):
        if (
            len(title) >= _MIN_QUOTED_LEN
            and title[0] == title[-1]
            and title[0] in "\"'`"
        ):
            title = title[1:-1].strip()
        else:
            break
    title = re.sub(r"\s+", " ", title)
    title = title.rstrip(".!?,;:")
    words = title.split(" ")
    if len(words) > MAX_TITLE_WORDS:
        title = " ".join(words[:MAX_TITLE_WORDS])
    if len(title) > MAX_TITLE_CHARS:
        title = title[: MAX_TITLE_CHARS - 3].rstrip() + "..."
    return title


async def charged_conversation_title(
    first_user_message: str,
    mock_model: MockModelFactory,
    *,
    user_id: UUID,
) -> str:
    """The thread's title, with what its model run spent charged to its payer."""
    meter = SpendMeter(
        allowance=spent_allowance(async_session_factory, user_id=user_id)
    )
    try:
        return await generate_conversation_title(first_user_message, mock_model, meter)
    finally:
        await charge_spend(async_session_factory, user_id=user_id, spent=meter.spent)


def title_model_id(provider: ModelProvider | None = None) -> str | None:
    pinned = pinned_model()
    if pinned is not None:
        return pinned
    try:
        return get_smallest_model(provider or get_settings().default_provider).id
    except LookupError:
        return None


async def generate_conversation_title(
    first_user_message: str,
    mock_model: MockModelFactory,
    meter: SpendMeter,
    provider: ModelProvider | None = None,
) -> str:
    """Generate a short conversation title from the user's first message.

    :param first_user_message: The text of the first user message.
    :param provider: Provider whose smallest model should be used. Defaults
        to the configured ``settings.default_provider``.
    :param mock_model: The assistant's test double, used when the chat
        provider is the mock one.
    :param meter: Records what the title's model run spends.
    :returns: A trimmed, formatted title of at most 7 words / 60 chars. If
        generation fails, returns a truncated-first-message fallback.
    """
    cleaned = first_user_message.strip()
    if not cleaned:
        return "New conversation"

    is_mock = is_mock_deployment()
    resolved_id = title_model_id(provider)
    if resolved_id is None and not is_mock:
        return _fallback_title(first_user_message)
    model_id = resolved_id or "mock:deterministic"
    try:
        model = mock_model() if is_mock else keyed_model(model_id)
    except ProviderKeyError:
        return _fallback_title(first_user_message)
    agent: Agent[None, str] = Agent(
        model,
        output_type=str,
        instructions=_TITLE_INSTRUCTIONS,
        model_settings=build_model_settings(model_id),
        retries=1,
        name="conversation-title",
        defer_model_check=True,
        capabilities=[meter.on(model_id)],
    )
    try:
        result = await agent.run(
            f"User's first message:\n{cleaned}",
            usage_limits=_TITLE_USAGE_LIMITS,
        )
    except (
        AgentRunError,
        UserError,
        ProviderKeyError,
        httpx.HTTPError,
        TimeoutError,
        OSError,
    ):
        return _fallback_title(first_user_message)

    return _trim_title(result.output) or _fallback_title(first_user_message)
