"""Pinned instructions any assistant can render: what it knows about the user."""

from __future__ import annotations

import json
from typing import Protocol

from assistant_core.memory.schemas import MemoryValue
from pydantic_ai.tools import RunContext

from strategist.domain.clipped import clipped_text

_CONTENT_PREVIEW_MAX = 160


class CarriesMemories(Protocol):
    """Deps that hold the memories retrieved for the turn.

    The Lead and the sub-agents keep them on containers of their own, so the
    render binds to the field rather than to one of the two types.
    """

    retrieved_memories: list[MemoryValue]


def _content_suffix(content: dict[str, object]) -> str:
    if not content:
        return ""
    compact = json.dumps(content, sort_keys=True, separators=(",", ":"), default=str)
    return f" ({clipped_text(compact, _CONTENT_PREVIEW_MAX)})"


def pinned_user_memories(ctx: RunContext[CarriesMemories]) -> str | None:
    memories = ctx.deps.retrieved_memories
    if not memories:
        return None
    lines = [
        "## What you know about this user",
        (
            "Apply these preferences unless the researcher overrides them (note in "
            "one line when applied). To update one, call remember with its exact name:"
        ),
    ]
    for m in memories:
        tags_str = f" [{', '.join(m.tags)}]" if m.tags else ""
        lines.append(
            f"- [{m.kind}] {m.name}{tags_str}: {m.summary}{_content_suffix(m.content)}"
        )
    return "\n".join(lines)
