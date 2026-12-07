"""Search definitions and the transcript listing plasmodb published, as recorded.

The client library ships some recordings as package data; the ones only this
suite reads live under ``tests/fixtures/wdk``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from functools import cache
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict, JsonValue
from veupathdb.domain import SearchContext
from veupathdb.domain.parameters import ParamValue, VocabOption
from veupathdb.domain.strategy import StepValidation
from veupathdb.errors import WDKError
from veupathdb.testing.wdk_fixtures import RecordedWDKResponse
from veupathdb.wdk import VEuPathDBClient, WDKParameter, WDKSearch, WDKSearchResponse
from veupathdb_mcp import catalog, tool_payloads
from veupathdb_mcp.catalog import (
    NOTHING_READ,
    BoundValues,
    MovedParentError,
    ResolveContext,
    ResolvedSearch,
    SearchMatch,
    SearchNarrowing,
    ValidationCallbacks,
    read_under_parents,
)
from veupathdb_mcp.tool_payloads import SearchListing

from strategist.ai.tools.standalone import _variant_judgement, stated_typing
from strategist.services.eda import analysis_kinds
from strategist.services.strategies import (
    canonical_ops,
    commit_tree,
    record_classes,
    sheet_params,
)
from strategist.tests._support.catalog_builders import serve_search_details
from strategist.tests._support.filter_reads import NoFilterReads
from strategist.tests._support.qa_recording import client_recording, qa_recording

_SUITE = Path(__file__).resolve().parents[1] / "fixtures" / "wdk"
_NO_NARROWING = SearchNarrowing()


class _Listing(BaseModel):
    """The recorded listing: every search of the record type and its parameter names."""

    model_config = ConfigDict(extra="ignore")

    searches: list[WDKSearch]


def _suite(fixture: str) -> RecordedWDKResponse:
    return RecordedWDKResponse.model_validate_json(
        qa_recording(_SUITE / f"{fixture}.json").read_text()
    )


def _vocabulary(held: JsonValue, terms: Sequence[VocabOption]) -> JsonValue:
    match held:
        case {"data": _}:
            return {
                "data": {"term": "@@fake@@", "display": "@@fake@@"},
                "children": [
                    {"data": {"term": t.value, "display": t.display}, "children": []}
                    for t in terms
                ],
            }
        case _:
            return [[t.value, t.display, None] for t in terms]


def declaring(
    search: WDKSearch, terms: Mapping[str, Sequence[VocabOption]]
) -> WDKSearch:
    raw = search.model_dump(by_alias=True, mode="json")
    for declared in raw["parameters"]:
        if declared["name"] in terms:
            declared["vocabulary"] = _vocabulary(
                declared["vocabulary"], terms[declared["name"]]
            )
    return WDKSearch.model_validate(raw)


def client_search(fixture: str) -> WDKSearch:
    """A definition the client library recorded."""
    body = client_recording(fixture).json_body()
    return WDKSearchResponse.model_validate(body).search_data


def suite_search(fixture: str) -> WDKSearch:
    """A definition this suite recorded."""
    return suite_response(fixture).search_data


def suite_response(fixture: str) -> WDKSearchResponse:
    return WDKSearchResponse.model_validate(_suite(fixture).json_body())


@cache
def _recorded_listing(fixture: str) -> tuple[WDKSearch, ...]:
    body = _suite(fixture).json_body()
    return tuple(_Listing.model_validate(body).searches)


def _listing() -> tuple[WDKSearch, ...]:
    return _recorded_listing("transcript_search_param_names")


def transcript_listing() -> list[WDKSearch]:
    """Every plasmodb transcript search with the names of its parameters."""
    return list(_listing())


def toxodb_transcript_listing() -> list[WDKSearch]:
    """Every toxodb transcript search with the names of its parameters."""
    return list(_recorded_listing("transcript_search_param_names_toxodb"))


@cache
def _listed_names() -> frozenset[str]:
    return frozenset(s.url_segment for s in _listing())


async def _listed_under(search_name: str | None) -> str | None:
    """The record type plasmodb lists the search under, as the catalog finds it."""
    return "transcript" if search_name in _listed_names() else None


def _recorded_validation_callbacks() -> ValidationCallbacks:
    """Callbacks that find a search's record type in plasmodb's recorded
    transcript listing."""

    async def _resolve(_record_type: str | None, search_name: str | None) -> str | None:
        return await _listed_under(search_name)

    async def _hint(_search_name: str, _record_type: str | None) -> str | None:
        return None

    return ValidationCallbacks(
        resolve_record_type_for_search=_resolve, find_record_type_hint=_hint
    )


def serve_recorded_record_types(monkeypatch: pytest.MonkeyPatch) -> None:
    """Find each search's record type in plasmodb's recorded listing, wherever
    a binding, a write or a push asks the catalog."""
    for module in (canonical_ops, commit_tree):
        monkeypatch.setattr(
            module,
            "make_validation_callbacks",
            lambda _site_id: _recorded_validation_callbacks(),
        )

    async def _resolver(_site_id: str) -> Callable[[str], Awaitable[str | None]]:
        return _listed_under

    monkeypatch.setattr(record_classes, "make_record_type_resolver", _resolver)


def serve_recorded_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer ``list_search_listings`` with plasmodb's recorded transcript listing."""

    async def _listings(_site_id: str, _record_type: str) -> list[SearchListing]:
        return [
            SearchListing(name=s.url_segment, display_name=s.display_name)
            for s in _listing()
        ]

    monkeypatch.setattr(tool_payloads, "list_search_listings", _listings)


def serve_recorded_semantic_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer ``search_for_searches`` from plasmodb's recorded listing: every
    search whose name or display name shares a word with the query, ranked by
    the words shared."""

    async def _matches(
        _site_id: str,
        record_type: str | list[str] | None,
        query: str,
        *,
        about: ResolveContext | None,
        narrowing: SearchNarrowing = _NO_NARROWING,
        limit: int = 20,
    ) -> list[SearchMatch]:
        del about
        asked = {w for w in query.lower().split() if len(w) > 3} | {
            k.lower() for k in narrowing.keywords
        }
        ranked: list[tuple[int, WDKSearch]] = []
        for search in _listing():
            words = {
                *search.url_segment.lower().split(),
                *search.display_name.lower().split(),
            }
            shared = sum(1 for w in asked if any(w in word for word in words))
            if shared:
                ranked.append((shared, search))
        ranked.sort(key=lambda pair: (-pair[0], pair[1].url_segment))
        kind = record_type if isinstance(record_type, str) else "transcript"
        return [
            SearchMatch(
                name=s.url_segment,
                display_name=s.display_name,
                description=s.description or "",
                record_type=kind,
                relevance=float(shared),
            )
            for shared, s in ranked[:limit]
        ]

    monkeypatch.setattr(catalog, "search_for_searches", _matches)


def _response(definition: WDKSearch) -> WDKSearchResponse:
    return WDKSearchResponse(
        search_data=definition,
        validation=StepValidation(level="NONE", is_valid=False),
    )


def serve_recorded(
    monkeypatch: pytest.MonkeyPatch, definitions: Sequence[WDKSearch]
) -> None:
    """Answer every definition read of set_criterion from these recordings,
    and the record type's listing from plasmodb's."""
    by_name = {d.url_segment: d for d in definitions}

    async def _catalog(
        ctx: SearchContext, **_kw: object
    ) -> tuple[WDKSearchResponse, str]:
        if ctx.search_name not in by_name:
            msg = f"no recording of {ctx.search_name}"
            raise WDKError(msg, 404)
        return _response(by_name[ctx.search_name]), ctx.record_type

    monkeypatch.setattr(sheet_params, "fetch_search_details", _catalog)
    serve_stated_reads(monkeypatch, definitions)


def serve_recorded_definitions(
    monkeypatch: pytest.MonkeyPatch, definitions: Sequence[WDKSearch]
) -> None:
    """Answer every read of a search definition from these recordings, by name:
    the catalog's in ``validate_parameters`` and the WDK client's own.

    A recording holds no caller values, so the catalog reads it as the
    published definition and casts no verdict from it. A search with no
    recording is one the site does not publish.
    """
    by_name = {d.url_segment: d for d in definitions}

    def _recorded(search_name: str) -> WDKSearchResponse:
        if search_name not in by_name:
            msg = f"no recording of {search_name}"
            raise WDKError(msg, 404)
        return _response(by_name[search_name])

    async def _resolve(
        ctx: SearchContext,
        /,
        *,
        resolved_record_type: str,
        parameters: dict[str, ParamValue],
    ) -> ResolvedSearch:
        del resolved_record_type, parameters
        return ResolvedSearch(
            response=_recorded(ctx.search_name), values_were_read=False
        )

    async def _client_read(
        _client: VEuPathDBClient,
        _record_type: str,
        search_name: str,
        *,
        expand_params: bool = True,
    ) -> WDKSearchResponse:
        del expand_params
        return _recorded(search_name)

    serve_search_details(monkeypatch, _resolve)
    monkeypatch.setattr(VEuPathDBClient, "get_search_details", _client_read)


def serve_variant_judgement(
    monkeypatch: pytest.MonkeyPatch, definitions: Sequence[WDKSearch]
) -> None:
    """Judge each variant's values with the catalog's check against these
    recordings, under the record type the variant's search is listed under."""
    _serve_judgement(
        monkeypatch, {d.url_segment: _response(d) for d in definitions}, read=False
    )


def serve_variant_verdict(
    monkeypatch: pytest.MonkeyPatch, recorded: WDKSearchResponse
) -> None:
    _serve_judgement(
        monkeypatch, {recorded.search_data.url_segment: recorded}, read=True
    )


def _serve_judgement(
    monkeypatch: pytest.MonkeyPatch,
    responses: Mapping[str, WDKSearchResponse],
    *,
    read: bool,
) -> None:
    async def _resolve(
        ctx: SearchContext,
        /,
        *,
        resolved_record_type: str,
        parameters: dict[str, ParamValue],
    ) -> ResolvedSearch:
        del resolved_record_type, parameters
        return ResolvedSearch(
            response=responses[ctx.search_name], values_were_read=read
        )

    async def _listed(record_type: str | None, _search_name: str | None) -> str | None:
        return record_type

    async def _hint(_search_name: str, _record_type: str | None) -> str | None:
        return None

    async def _definition(
        _site_id: str, _record_type: str, search_name: str
    ) -> WDKSearch:
        return responses[search_name].search_data

    serve_search_details(monkeypatch, _resolve)
    monkeypatch.setattr(analysis_kinds, "read_search_definition", _definition)
    monkeypatch.setattr(
        _variant_judgement,
        "make_validation_callbacks",
        lambda _site_id: ValidationCallbacks(
            resolve_record_type_for_search=_listed, find_record_type_hint=_hint
        ),
    )


def serve_recorded_plasmodb(
    monkeypatch: pytest.MonkeyPatch, definitions: Sequence[WDKSearch]
) -> None:
    """A whole turn on plasmodb reads the recorded listing and these recorded
    definitions."""
    serve_recorded_listing(monkeypatch)
    serve_recorded_semantic_search(monkeypatch)
    serve_recorded(monkeypatch, definitions)
    serve_recorded_definitions(monkeypatch, definitions)
    serve_recorded_record_types(monkeypatch)


def serve_stated_reads(
    monkeypatch: pytest.MonkeyPatch, definitions: Sequence[WDKSearch]
) -> None:
    """Read each stated value with the catalog's reader against these recordings."""
    by_name = {d.url_segment: d for d in definitions}

    async def _read_on(
        search_name: str,
        stated: Mapping[str, JsonValue],
        about: ResolveContext | None,
        bound: Mapping[str, ParamValue],
        stale: list[MovedParentError] | None,
    ) -> BoundValues:
        async def fetch_at(_context: dict[str, str]) -> list[WDKParameter]:
            return list(by_name[search_name].parameters or [])

        return await read_under_parents(
            fetch_at, stated, NoFilterReads(), about=about, bound=bound, stale=stale
        )

    async def _read(
        _site_id: str,
        search_name: str,
        stated: Mapping[str, JsonValue] | None,
        *,
        about: ResolveContext | None,
        record_type: str | None = None,
        bound: Mapping[str, ParamValue],
    ) -> BoundValues:
        del record_type
        if not stated:
            return NOTHING_READ
        return await _read_on(search_name, stated, about, bound, None)

    async def _context(
        _site_id: str,
        search_name: str,
        stated: Mapping[str, JsonValue] | None,
        *,
        about: ResolveContext | None,
        record_type: str | None = None,
        bound: Mapping[str, ParamValue],
    ) -> tuple[BoundValues, list[MovedParentError]]:
        del record_type
        stale: list[MovedParentError] = []
        if not stated:
            return NOTHING_READ, stale
        return await _read_on(search_name, stated, about, bound, stale), stale

    monkeypatch.setattr(stated_typing, "read_stated_parameters", _read)
    monkeypatch.setattr(stated_typing, "read_stated_context", _context)
