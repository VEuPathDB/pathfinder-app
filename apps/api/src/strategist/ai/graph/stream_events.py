r"""Builders for the ``DataChunk``\ s that carry strategy telemetry to the
frontend as data parts on the assistant message."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from assistant_core.memory.store import StoredMemory
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import TypeAdapter
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.stream_part_payloads import ControlTestResults
from strategist.domain.memory import MemoryKind
from strategist.domain.reply_links import ReplyLinks
from strategist.domain.separation import SeparationReport
from strategist.domain.turn_facts import TurnFacts


def control_test_results_event(results: ControlTestResults) -> DataChunk:
    """Report the numbers one control test measured, as its own exhibit."""
    return DataChunk(
        type="data-control-test-results",
        data=results.model_dump(by_alias=True, mode="json"),
    )


def separation_result_event(report: SeparationReport) -> DataChunk:
    """Report what one separation run measured and what it offers."""
    return DataChunk(
        type="data-separation-result",
        data=report.model_dump(by_alias=True, mode="json"),
    )


def facts_event(facts: TurnFacts, *, part_id: str) -> DataChunk:
    """Report the facts the turn shows beside its reply."""
    return DataChunk(
        type="data-facts",
        id=part_id,
        data=facts.model_dump(by_alias=True, mode="json"),
    )


def reply_links_event(links: ReplyLinks, *, part_id: str) -> DataChunk:
    return DataChunk(
        type="data-reply-links",
        id=part_id,
        data=links.model_dump(by_alias=True, mode="json"),
    )


class RecalledMemory(CamelModel):
    """One memory a turn recalled, with the thread that wrote it and when."""

    key: str
    kind: MemoryKind
    name: str
    summary: str
    created_at: datetime
    source_conversation_id: UUID | None = None


class RecalledMemoriesPayload(CamelModel):
    memories: list[RecalledMemory]


_MEMORY_KIND: TypeAdapter[MemoryKind] = TypeAdapter(MemoryKind)


def recalled_memories_event(*, memories: list[StoredMemory]) -> DataChunk:
    """Report the memories recalled at turn start, each key of a kind once."""
    recalled: dict[tuple[str, str], RecalledMemory] = {}
    for m in memories:
        recalled.setdefault(
            (m.value.kind, m.key),
            RecalledMemory(
                key=m.key,
                kind=_MEMORY_KIND.validate_python(m.value.kind),
                name=m.value.name,
                summary=m.value.summary,
                created_at=m.value.created_at,
                source_conversation_id=m.value.source_conversation_id,
            ),
        )
    payload = RecalledMemoriesPayload(memories=list(recalled.values()))
    return DataChunk(
        type="data-memory-retrieved",
        data=payload.model_dump(by_alias=True, mode="json"),
    )


MemorySavedAction = Literal["saved", "updated", "forgotten"]


class SavedMemoryEvent(CamelModel):
    """One memory written, updated, or removed directly during a turn."""

    key: str
    kind: MemoryKind
    name: str
    summary: str
    action: MemorySavedAction
    site_id: str | None = None


def memory_saved_event(
    *,
    key: str,
    kind: MemoryKind,
    name: str,
    summary: str,
    action: MemorySavedAction,
    site_id: str | None = None,
) -> DataChunk:
    """Report a memory write or deletion made directly during a turn."""
    payload = SavedMemoryEvent(
        key=key,
        kind=kind,
        name=name,
        summary=summary,
        action=action,
        site_id=site_id,
    )
    return DataChunk(
        type="data-memory-saved",
        data=payload.model_dump(by_alias=True, mode="json"),
    )
