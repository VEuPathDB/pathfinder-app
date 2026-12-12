from __future__ import annotations

from datetime import datetime
from uuid import UUID

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import Field

from strategist.domain.memory import MemoryKind


class MemoryValue(CamelModel):
    """One stored memory on the wire.

    The runtime holds a kind to a name's shape; which names exist is this
    application's, so the wire names them.
    """

    kind: MemoryKind
    name: str
    summary: str
    tags: list[str] = Field(default_factory=list)
    site_id: str | None = None
    content: dict[str, object]
    auto_retrieve: bool = True
    source_conversation_id: UUID | None = None
    created_at: datetime
    last_used_at: datetime | None = None


class MemoryItem(CamelModel):
    key: str
    value: MemoryValue


class MemoryListResponse(CamelModel):
    """Paginated list, grouped by namespace.

    ``page_size`` and ``offset`` echo the query params. ``has_more`` is
    ``True`` when at least one requested namespace returned a full page, and
    ``has_more_by_kind`` reports the flag per namespace so clients can paginate
    one section without clearing others.
    """

    gene_set_notes: list[MemoryItem]
    strategies: list[MemoryItem]
    preferences: list[MemoryItem]
    knowledge: list[MemoryItem]
    cases: list[MemoryItem]
    page_size: int
    offset: int
    has_more: bool
    has_more_by_kind: dict[MemoryKind, bool] = Field(default_factory=dict)


class MemoryCreateRequest(CamelModel):
    kind: MemoryKind
    name: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=400)
    tags: list[str] = Field(default_factory=list, max_length=8)
    site_id: str | None = None
    content: dict[str, object] = Field(default_factory=dict)
    auto_retrieve: bool = True


class MemoryEditRequest(CamelModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, min_length=1, max_length=400)
    tags: list[str] | None = Field(default=None, max_length=8)
    content: dict[str, object] | None = None
    auto_retrieve: bool | None = None


class MemorySearchResponse(CamelModel):
    hits: list[MemoryItem]
