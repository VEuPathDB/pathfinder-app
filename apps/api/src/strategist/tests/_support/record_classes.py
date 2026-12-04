"""The record classes each search declares, served offline from the recorded
search definitions under ``tests/fixtures/wdk``."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection, Mapping
from functools import cache
from pathlib import Path

import pytest
from veupathdb.domain import SearchContext
from veupathdb.domain.strategy import StepValidation
from veupathdb.errors import WDKError
from veupathdb.testing.wdk_fixtures import RecordedWDKResponse
from veupathdb.wdk import WDKParameter, WDKRecordType, WDKSearch, WDKSearchResponse

from strategist.services.strategies import record_classes, sheet_params
from strategist.tests._support.organism_reads import TRANSCRIPT

_SUITE = Path(__file__).resolve().parents[1] / "fixtures" / "wdk"
# The compound record type as plasmodb publishes it.
COMPOUND = WDKRecordType(
    url_segment="compound",
    display_name="Compound",
    display_name_plural="Compounds",
    short_display_name="Compound",
)


@cache
def recorded_searches() -> dict[str, WDKSearch]:
    """Every search definition this suite recorded, by search name."""
    found: dict[str, WDKSearch] = {}
    for path in sorted(_SUITE.glob("search_*.json")):
        body = RecordedWDKResponse.model_validate_json(path.read_text()).json_body()
        search = WDKSearchResponse.model_validate(body).search_data
        found.setdefault(search.url_segment, search)
    return found


async def _recorded_details(
    ctx: SearchContext, **_kw: object
) -> tuple[WDKSearchResponse, str]:
    search = recorded_searches().get(ctx.search_name)
    if search is None:
        msg = f"no recording of {ctx.search_name}"
        raise WDKError(msg, 404)
    validation = StepValidation(level="NONE", is_valid=False)
    return WDKSearchResponse(search_data=search, validation=validation), ctx.record_type


def _recorded_fetch_at(
    _site_id: str, _record_type: str, search_name: str
) -> Callable[[dict[str, str]], Awaitable[list[WDKParameter]]]:
    async def fetch_at(_context: dict[str, str]) -> list[WDKParameter]:
        search = recorded_searches().get(search_name)
        if search is None:
            msg = f"no recording of {search_name}"
            raise WDKError(msg, 404)
        return list(search.parameters or [])

    return fetch_at


def serve_recorded_sheets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer each search sheet read from the recorded definitions, under any
    values with the published vocabularies."""
    monkeypatch.setattr(sheet_params, "fetch_search_details", _recorded_details)
    monkeypatch.setattr(sheet_params, "wdk_fetch_under_parents_at", _recorded_fetch_at)


def serve_record_classes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer each recorded search's record classes and definition; any other
    search is unlisted."""
    monkeypatch.setattr(sheet_params, "fetch_search_details", _recorded_details)

    async def _searches(_site_id: str, record_type: str) -> list[WDKSearch]:
        return [
            s
            for s in recorded_searches().values()
            if s.output_record_class_name == record_type
        ]

    async def _record_types(_site_id: str) -> list[WDKRecordType]:
        return [TRANSCRIPT, COMPOUND]

    list_searches_under(monkeypatch, TRANSCRIPT.url_segment, ())
    monkeypatch.setattr(record_classes, "get_raw_searches", _searches)
    monkeypatch.setattr(record_classes, "get_raw_record_types", _record_types)


def list_searches_under(
    monkeypatch: pytest.MonkeyPatch, record_type: str, search_names: Collection[str]
) -> None:
    """List each named search under the record type, beside the recorded ones."""

    async def _resolver(_site_id: str) -> Callable[[str], Awaitable[str | None]]:
        async def _listed_under(search_name: str) -> str | None:
            if search_name in search_names:
                return record_type
            search = recorded_searches().get(search_name)
            return None if search is None else search.output_record_class_name

        return _listed_under

    monkeypatch.setattr(record_classes, "make_record_type_resolver", _resolver)


def list_every_search_under(monkeypatch: pytest.MonkeyPatch, record_type: str) -> None:
    async def _resolver(_site_id: str) -> Callable[[str], Awaitable[str | None]]:
        async def _listed_under(search_name: str) -> str | None:
            search = recorded_searches().get(search_name)
            if search is None or search.output_record_class_name is None:
                return record_type
            return search.output_record_class_name

        return _listed_under

    monkeypatch.setattr(record_classes, "make_record_type_resolver", _resolver)


def list_each_search_under(
    monkeypatch: pytest.MonkeyPatch, listing: Mapping[str, str]
) -> None:
    async def _resolver(_site_id: str) -> Callable[[str], Awaitable[str | None]]:
        async def _listed_under(search_name: str) -> str | None:
            return listing.get(search_name)

        return _listed_under

    monkeypatch.setattr(record_classes, "make_record_type_resolver", _resolver)
