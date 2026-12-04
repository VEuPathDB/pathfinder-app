"""The counts the site returns for other readings of a bound value, by the
rule its parameter class names. A turn reads one configuration once."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from veupathdb import get_logger
from veupathdb.domain.parameters import (
    NumberValue,
    ParamValue,
    StringValue,
    from_wire,
)
from veupathdb.errors import VEuPathDBError, WDKError
from veupathdb.wdk import SiteSearchResponse, get_site_router
from veupathdb_mcp.catalog import ParameterInfo
from veupathdb_mcp.wdk import count_search_answer

from strategist.domain.strategy.text_expression import TextExpression
from strategist.domain.strategy.value_binding import pick_terms
from strategist.services.strategies.slow_searches import timed

logger = get_logger(__name__)

CountKey = tuple[str, str, str, str]
ReachKey = tuple[str, str, tuple[str, ...]]

_MEASURED_SOURCES = frozenset({"default", "chosen"})
# A number the site publishes no bound for is read at zero.
_UNBOUNDED_READING = 0.0
# Each reading of a bind, apart from the bind's own count, has this long once it
# is sent; a reading that has not arrived by then is recorded as not measured.
MEASUREMENT_BUDGET_SECONDS = 20.0
_SLOW_SEARCH = "the site counts this search too slowly to count its other readings"


@dataclass
class TurnCounts:
    """The site-search answers one turn read. A count is read through the site
    client, whose turn holder sends each report once."""

    reaches: dict[ReachKey, SiteSearchResponse] = field(default_factory=dict)

    async def count(
        self,
        site_id: str,
        record_type: str,
        search_name: str,
        params: Mapping[str, ParamValue],
        *,
        timeout_seconds: float,
    ) -> int | None:
        """The records one configuration of the search answers, None when the
        service did not answer it."""
        try:
            return await timed(
                site_id,
                search_name,
                count_search_answer(
                    site_id,
                    record_type,
                    search_name,
                    params,
                    timeout_seconds=timeout_seconds,
                ),
            )
        except WDKError as exc:
            logger.warning("Count did not answer", site_id=site_id, error=str(exc))
            return None

    async def reach(
        self,
        site_id: str,
        phrase: str,
        organisms: Sequence[str],
        *,
        timeout_seconds: float,
    ) -> SiteSearchResponse | None:
        """The site search's answer for the phrase, None when it did not answer."""
        key = (site_id, phrase, tuple(organisms))
        if key not in self.reaches:
            try:
                async with asyncio.timeout(timeout_seconds):
                    answer = await (
                        get_site_router()
                        .get_site_search_client(site_id)
                        .search(phrase, organisms=list(organisms) or None, limit=0)
                    )
            except (VEuPathDBError, TimeoutError) as exc:
                logger.warning(
                    "Site search did not answer", site_id=site_id, error=str(exc)
                )
                return None
            self.reaches[key] = answer
        return self.reaches[key]


@dataclass(frozen=True)
class MeasuredBinding:
    """A bound search as its count ran: the values it sent and what it counted."""

    site_id: str
    record_type: str
    search_name: str
    params: Mapping[str, ParamValue]
    count: int | None
    organism_param: str | None = None

    def organisms(self) -> list[str]:
        held = self.params.get(self.organism_param or "")
        return [] if held is None else pick_terms(held)


@dataclass(frozen=True)
class _Reads:
    """The reads of one bind, each given the measurement budget once it is sent."""

    counts: TurnCounts
    binding: MeasuredBinding
    bound: int

    async def count_with(self, values: Mapping[str, ParamValue]) -> int | None:
        """The records the binding answers with these values in place of its own."""
        b = self.binding
        return await self.counts.count(
            b.site_id,
            b.record_type,
            b.search_name,
            {**b.params, **values},
            timeout_seconds=MEASUREMENT_BUDGET_SECONDS,
        )

    async def reach(self, phrase: str) -> SiteSearchResponse | None:
        b = self.binding
        return await self.counts.reach(
            b.site_id,
            phrase,
            b.organisms(),
            timeout_seconds=MEASUREMENT_BUDGET_SECONDS,
        )


def _at(value: ParamValue, reading: float) -> ParamValue | None:
    """The value the parameter sends at the reading, in the value's own kind."""
    match value:
        case NumberValue():
            return NumberValue(value=reading)
        case StringValue():
            return StringValue(value=NumberValue(value=reading).to_wire())
        case _:
            return None


def _bounds(value: ParamValue, info: ParameterInfo) -> list[tuple[ParamValue, str]]:
    """Each value the loosest bound may sit at, and how a reader is shown it.

    A range reads its published bounds whole; a number reads each published
    bound, and zero when the site publishes neither.
    """
    if info.param_kind == "number-range":
        if info.min is None or info.max is None:
            return []
        whole = from_wire(
            "number-range", json.dumps({"min": info.min, "max": info.max})
        )
        shown = f"{NumberValue(value=info.min).to_wire()} to "
        return [(whole, shown + NumberValue(value=info.max).to_wire())]
    bounds = [b for b in (info.min, info.max) if b is not None] or [_UNBOUNDED_READING]
    return [
        (at, NumberValue(value=bound).to_wire())
        for bound in bounds
        if (at := _at(value, bound)) is not None
    ]


def _quoted(value: ParamValue) -> str | None:
    """The text with each operand of several words quoted, else None.

    The text as sent matches any of its words, so the bind's own count is the
    words reading and this is the phrase reading, whoever wrote the text.
    """
    match value:
        case StringValue(value=text):
            return TextExpression(text=text).phrase_reading()
        case _:
            return None
