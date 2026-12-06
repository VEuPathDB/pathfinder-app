"""Pinned instructions any assistant can render: what it knows about the user."""

from __future__ import annotations

from typing import Protocol

from assistant_core.memory.schemas import MemoryValue
from pydantic_ai.tools import RunContext


class CarriesMemories(Protocol):
    """Deps that hold the memories retrieved for the turn.

    The Lead and the sub-agents keep them on containers of their own, so the
    render binds to the field rather than to one of the two types.
    """

    retrieved_memories: list[MemoryValue]


def pinned_user_memories(ctx: RunContext[CarriesMemories]) -> str | None:
    memories = ctx.deps.retrieved_memories
    if not memories:
        return None
    lines = ["## What you know about this user"]
    for m in memories:
        tags_str = f" [{', '.join(m.tags)}]" if m.tags else ""
        lines.append(f"- [{m.kind}] {m.name}{tags_str}: {m.summary}")
    return "\n".join(lines)
