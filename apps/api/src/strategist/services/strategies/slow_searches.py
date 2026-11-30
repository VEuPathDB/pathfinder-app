from __future__ import annotations

import time
from collections.abc import Awaitable

from cachetools import TTLCache

from strategist.platform.config import get_settings

SLOW_MARK_SECONDS = 3600.0

_SLOW_SEARCHES: TTLCache[tuple[str, str], bool, float] = TTLCache(
    maxsize=512, ttl=SLOW_MARK_SECONDS, timer=time.monotonic
)


def counts_slowly(site_id: str, search_name: str) -> bool:
    return (site_id, search_name) in _SLOW_SEARCHES


async def timed[T](site_id: str, search_name: str, count: Awaitable[T]) -> T:
    start = time.monotonic()
    try:
        return await count
    finally:
        if time.monotonic() - start >= get_settings().slow_count_seconds:
            _SLOW_SEARCHES[(site_id, search_name)] = True
