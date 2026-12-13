"""WDK filter-parameter selection counts and cross-facet overlap summaries."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from veupathdb.domain.parameters import (
    FilterClause,
    FilterFacet,
    FilterFacets,
    FilterValue,
    ParamValue,
    wire_map,
)
from veupathdb.wdk import (
    WDKFilterParam,
    WDKOntologyTermSummary,
    get_wdk_client,
    in_turn_line,
)
from veupathdb_mcp.catalog import (
    ParameterInfo,
    narrowed_or_published,
    read_search_under,
    resolve_search_record_type,
)

_MAX_CROSS_FACETS = 3
_MAX_FACET_VALUES = 20


@dataclass(frozen=True, slots=True)
class FilterSelectionQuery:
    """Candidate filter clauses and facet narrowing passed from parameter inspection."""

    active_filter: FilterValue
    parent_context: Mapping[str, ParamValue]
    record_type: str | None = None
    query: str | Sequence[str] | None = None


@dataclass(frozen=True, slots=True)
class _FilterWireTarget:
    """Resolved WDK search coordinate and context map for a filter count query."""

    site_id: str
    record_type: str
    search_name: str
    parameter_id: str
    wire_ctx: Mapping[str, str]


def _query_terms(query: str | Sequence[str] | None) -> list[str]:
    if query is None:
        return []
    raw = [query] if isinstance(query, str) else list(query)
    return [term.strip().casefold() for term in raw if term.strip()]


def _facet_rank(facet: FilterFacet, terms: Sequence[str]) -> tuple[int, str] | None:
    term_low = facet.term.casefold()
    disp_low = facet.display.casefold()
    for t in terms:
        if t in (term_low, disp_low):
            return (0, facet.display)
    for t in terms:
        if t in term_low or t in disp_low:
            return (1, facet.display)
    words = {w for t in terms for w in t.replace("-", " ").split()}
    facet_words = set(term_low.replace("_", " ").split()) | set(
        disp_low.replace("-", " ").split()
    )
    if words & facet_words:
        return (2, facet.display)
    return None


def _matching_facets(
    facets: Sequence[FilterFacet], terms: Sequence[str]
) -> list[FilterFacet]:
    if not terms:
        return []
    scored: list[tuple[tuple[int, str], FilterFacet]] = []
    for facet in facets:
        if facet.ranged:
            continue
        rank = _facet_rank(facet, terms)
        if rank is not None:
            scored.append((rank, facet))
    scored.sort(key=lambda item: item[0])
    return [facet for _, facet in scored[:_MAX_CROSS_FACETS]]


def _clause_label(clause: FilterClause, facets: FilterFacets | None) -> str:
    if facets is not None:
        found = facets.find(clause.field)
        if found is not None:
            return f"{found.display} ({clause.field})"
    return clause.field


async def _per_clause_breakdown(
    target: _FilterWireTarget,
    filters: Sequence[FilterClause],
    facets: FilterFacets | None,
) -> str:
    client = get_wdk_client(target.site_id)
    pieces: list[str] = []
    for clause in filters:
        async with in_turn_line(target.site_id):
            single = await client.get_filter_summary_counts(
                target.record_type,
                target.search_name,
                target.parameter_id,
                dict(target.wire_ctx),
                filters=[clause],
            )
        pieces.append(
            f"{_clause_label(clause, facets)} selects {single.native_filtered:,}"
        )
    return f"Per-clause counts: {'; '.join(pieces)}; combined selects 0."


def _format_facet_matches(facet: FilterFacet, summary: WDKOntologyTermSummary) -> str:
    nonzero = sorted(
        (vc for vc in summary.value_counts if vc.filtered_count > 0),
        key=lambda vc: (-vc.filtered_count, vc.value),
    )
    if not nonzero:
        return f"Under active filters, {facet.display} ({facet.term}) has no matching values."
    shown = nonzero[:_MAX_FACET_VALUES]
    listed = ", ".join(f"{vc.value} ({vc.filtered_count:,})" for vc in shown)
    suffix = (
        f" (showing {len(shown)} of {len(nonzero)})"
        if len(nonzero) > len(shown)
        else ""
    )
    return f"Under active filters, {facet.display} ({facet.term}) matches: {listed}{suffix}."


async def filter_selection_note(
    site_id: str,
    search_name: str,
    info: ParameterInfo,
    selection: FilterSelectionQuery,
) -> str | None:
    """Return WDK selected-record counts and surviving facet values for a filter."""
    if info.type != "filter" or not selection.active_filter.filters:
        return None
    parameter_id = info.name
    rt = await resolve_search_record_type(site_id, search_name, selection.record_type)
    bound_wire = wire_map(selection.parent_context)
    under = await read_search_under(site_id, rt, search_name, bound_wire)
    all_params = narrowed_or_published(under, search_name).search_data.parameters or []
    defaults = {
        param.name: param.initial_display_value
        for param in all_params
        if param.initial_display_value is not None
    }
    param_def = next(
        (
            p
            for p in all_params
            if p.name == parameter_id and isinstance(p, WDKFilterParam)
        ),
        None,
    )
    unit = (
        param_def.filter_data_type_display_name if param_def is not None else None
    ) or "records"
    wire_ctx = {**defaults, **bound_wire, parameter_id: FilterValue().to_wire()}
    target = _FilterWireTarget(site_id, rt, search_name, parameter_id, wire_ctx)
    client = get_wdk_client(site_id)
    filters = selection.active_filter.filters
    async with in_turn_line(site_id):
        counts = await client.get_filter_summary_counts(
            rt, search_name, parameter_id, wire_ctx, filters=filters
        )
    facets = info.facets()
    parts = [
        f"Active filters select {counts.native_filtered:,} of {counts.native_unfiltered:,} {unit}."
    ]
    if counts.native_filtered == 0 and len(filters) > 1:
        parts.append(await _per_clause_breakdown(target, filters, facets))
    terms = _query_terms(selection.query)
    for facet in _matching_facets(facets.root, terms):
        siblings = [c for c in filters if c.field != facet.term]
        async with in_turn_line(site_id):
            summary = await client.get_ontology_term_summary(
                rt, search_name, parameter_id, facet.term, wire_ctx, filters=siblings
            )
        parts.append(_format_facet_matches(facet, summary))
    return " ".join(parts)


async def empty_filter_probe_note(
    site_id: str,
    search_name: str,
    record_type: str,
    effective_params: Mapping[str, str],
    typed_params: Mapping[str, ParamValue],
) -> str | None:
    """When a probed search returns 0 genes, explain any empty WDK filter selection."""
    client = get_wdk_client(site_id)
    notes: list[str] = []
    for name, value in typed_params.items():
        if not isinstance(value, FilterValue) or not value.filters:
            continue
        wire_ctx = {**effective_params, name: FilterValue().to_wire()}
        async with in_turn_line(site_id):
            counts = await client.get_filter_summary_counts(
                record_type, search_name, name, wire_ctx, filters=value.filters
            )
        if counts.native_filtered != 0:
            continue
        target = _FilterWireTarget(site_id, record_type, search_name, name, wire_ctx)
        breakdown = (
            f"{await _per_clause_breakdown(target, value.filters, None)} "
            if len(value.filters) > 1
            else ""
        )
        notes.append(
            f"Filter {name} selects 0 of {counts.native_unfiltered:,} records. "
            f"{breakdown}Re-read {name} with get_parameter_options passing candidate "
            "clauses in context_values and query='<facet>' to inspect overlapping values."
        )
    return " ".join(notes) if notes else None


__all__ = ["FilterSelectionQuery", "empty_filter_probe_note", "filter_selection_note"]
