"""Result counts from WDK for one bound criterion, and the session bookkeeping
around the counts a strategy holds."""

from collections.abc import Iterable, Iterator, Mapping

from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import StrategyStep
from veupathdb_mcp.wdk import count_search_answer

from strategist.services.strategies.slow_searches import timed
from strategist.services.strategies.sync_state import WDKSyncState


async def count_bound_criterion(
    site_id: str,
    record_type: str,
    search_name: str,
    params: Mapping[str, ParamValue],
) -> int | None:
    """The records the bound search answers, or None when no count arrives.

    The count waits as long as the client does: the site keeps running a search
    the client stops waiting for.
    """
    return await timed(
        site_id,
        search_name,
        count_search_answer(site_id, record_type, search_name, params),
    )


def _the_step_and_what_reads_it(
    steps: Mapping[str, StrategyStep], step_id: str
) -> Iterator[str]:
    """The step, and every step that takes it as an input, up to the root."""
    readers = {i: s.id for s in steps.values() for i in s.input_ids()}
    current: str | None = step_id
    seen: set[str] = set()
    while current is not None and current not in seen:
        seen.add(current)
        yield current
        current = readers.get(current)


def invalidate_counts_for(
    sync_state: WDKSyncState,
    step_ids: Iterable[str],
    *,
    steps: Mapping[str, StrategyStep],
) -> None:
    """Mark the cached counts of ``step_ids`` and of their ancestors unknown.

    A combine answers over its inputs, so a step whose search changed takes
    every step above it with it. ``None`` means the count must be recomputed.
    A stale integer reads as fact.
    """
    for step_id in step_ids:
        for affected in _the_step_and_what_reads_it(steps, step_id):
            if affected in sync_state.step_counts:
                sync_state.step_counts[affected] = None
