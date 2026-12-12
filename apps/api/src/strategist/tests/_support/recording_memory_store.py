"""A memory store that keeps one payload per namespace and key in a dict."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from langgraph.store.base import Item, SearchItem
from langgraph.store.postgres.aio import AsyncPostgresStore


def _match_score(payload: dict[str, Any], query: str) -> float:
    tokens = [tok for tok in query.lower().split() if tok]
    if not tokens:
        return 0.5
    haystack = " ".join(
        [
            str(payload.get("name", "")),
            str(payload.get("summary", "")),
            " ".join(str(t) for t in payload.get("tags", ())),
        ]
    ).lower()
    hits = sum(1 for tok in tokens if tok in haystack)
    return 0.4 + 0.6 * (hits / len(tokens))


class RecordingMemoryStore(AsyncPostgresStore):
    """Keeps one payload per namespace and key, as the real store does."""

    def __init__(self) -> None:
        self.rows: dict[tuple[tuple[str, ...], str], dict[str, Any]] = {}
        self._task = None

    async def aput(self, *args: Any, **kwargs: Any) -> None:
        namespace, key, payload = args[0], args[1], args[2]
        del kwargs
        self.rows[(tuple(namespace), key)] = payload

    async def aget(self, *args: Any, **kwargs: Any) -> Item | None:
        del kwargs
        namespace, key = tuple(args[0]), args[1]
        payload = self.rows.get((namespace, key))
        if payload is None:
            return None
        return Item(
            value=payload,
            key=key,
            namespace=namespace,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

    async def adelete(self, *args: Any, **kwargs: Any) -> None:
        del kwargs
        namespace, key = tuple(args[0]), args[1]
        self.rows.pop((namespace, key), None)

    async def asearch(self, *args: Any, **kwargs: Any) -> list[SearchItem]:
        prefix = tuple(args[0])
        query = kwargs.get("query")
        limit = int(kwargs.get("limit", 10))
        offset = int(kwargs.get("offset", 0))
        now = datetime.now(UTC)
        matched = [
            (ns, key, payload)
            for (ns, key), payload in self.rows.items()
            if ns[: len(prefix)] == prefix
        ]
        if query is not None:
            scored = [
                (
                    SearchItem(
                        namespace=ns,
                        key=key,
                        value=payload,
                        created_at=now,
                        updated_at=now,
                        score=_match_score(payload, str(query)),
                    )
                )
                for ns, key, payload in matched
            ]
            scored.sort(key=lambda item: float(item.score or 0.0), reverse=True)
            return scored[offset : offset + limit]
        items = [
            SearchItem(
                namespace=ns,
                key=key,
                value=payload,
                created_at=now,
                updated_at=now,
                score=None,
            )
            for ns, key, payload in matched
        ]
        return items[offset : offset + limit]
