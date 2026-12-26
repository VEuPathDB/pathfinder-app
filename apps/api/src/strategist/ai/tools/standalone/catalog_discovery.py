"""Catalog inspection tools: search overview and parameter vocabularies.

Tools that take an opaque identifier (search name, parameter id) raise
``ModelRetry`` with did-you-mean candidates so the model corrects itself in
the same step.
"""

import asyncio
from typing import Annotated

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.domain.parameters import FilterValue
from veupathdb.errors import ValidationError
from veupathdb_mcp.catalog import (
    GetParameterOptionsResult,
    ParameterInfo,
    ParameterNotOnSearch,
    ParentContextRequired,
    SearchInspection,
    SearchOverviewResult,
    SiteSetParameterError,
    UnknownSearchError,
    UnlistedSearchError,
    VocabNarrowing,
    inspect_search,
    read_parameter_options,
)

from strategist.ai.agents.state import ParamVocabSnapshot
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone._catalog_models import register_search
from strategist.ai.tools.standalone.stated_typing import typed_context_read
from strategist.domain.listed_names import joined
from strategist.services.strategies.filter_summary import (
    FilterSelectionQuery,
    filter_selection_note,
)
from strategist.services.strategies.organism_elsewhere import (
    organism_home,
    takes_this_sites_genes,
)

_MAX_OVERVIEW_BATCH = 8
_EDA_OVERVIEW_GUIDANCE = (
    "Call search_studies and describe_study to locate the study and its "
    "variables, then call open_study_analysis to unlock read_study_filter_sheet, "
    "set_study_filters, preview_study_subset, run_study_comparison, run_study_pca, "
    "export_study_subset, and export_de_genes (once a comparison completes). "
    "Exported steps are ordinary WDK steps combinable via "
    "placement={'kind': 'beside_root', 'operator': ...} or combine_drafts."
)


def _with_eda_guidance(overview: SearchOverviewResult) -> SearchOverviewResult:
    if not overview.eda_guidance:
        return overview
    return overview.model_copy(
        update={"eda_guidance": f"{overview.eda_guidance} {_EDA_OVERVIEW_GUIDANCE}"}
    )


class SearchOverviewEntry(CamelModel):
    """Result for one requested search in a batched ``get_search_overview`` call."""

    model_config = ConfigDict(frozen=True)

    search_name: str
    overview: SearchOverviewResult | None = None
    error: str | None = None


class SearchOverviewBatchResult(CamelModel):
    """Batched search-overview output (1 to 8 searches) with per-item errors."""

    model_config = ConfigDict(frozen=True)

    searches: list[SearchOverviewEntry]


async def _inspect_one(
    deps: AgentDeps, search_name: str, record_type: str | None
) -> SearchInspection | str:
    try:
        return await inspect_search(
            deps.site_id,
            search_name,
            record_type=record_type,
            query=deps.agent_state.goal,
        )
    except UnknownSearchError as exc:
        return exc.guidance


async def get_search_overview(
    ctx: RunContext[AgentDeps],
    search_names: Annotated[
        list[str], Field(min_length=1, max_length=_MAX_OVERVIEW_BATCH)
    ],
    record_type: str | None = None,
) -> ToolReturn[SearchOverviewBatchResult]:
    """Read parameter schemas and dependencies for 1 to 8 searches in parallel.

    Call this before probing or building a search so each parameter shape is
    known. Each search succeeds or fails independently; pass a list such as
    ``['GenesWithSignalPeptide', 'GenesByTMHMM']``.

    Args:
        ctx: Agent run context.
        search_names: 1 to 8 WDK search names (urlSegment).
        record_type: Record type. Omit to auto-resolve per search (recommended).
    """
    deps = ctx.deps
    unique_names = list(dict.fromkeys(search_names))
    outcomes = await asyncio.gather(
        *(_inspect_one(deps, name, record_type) for name in unique_names)
    )
    entries: list[SearchOverviewEntry] = []
    succeeded = 0
    for name, outcome in zip(unique_names, outcomes, strict=True):
        if isinstance(outcome, str):
            entries.append(SearchOverviewEntry(search_name=name, error=outcome))
            continue
        register_search(deps.agent_state, outcome.definition, outcome.record_type)
        entries.append(
            SearchOverviewEntry(
                search_name=name, overview=_with_eda_guidance(outcome.overview)
            )
        )
        succeeded += 1

    if succeeded == 0:
        msg = "; ".join(f"{e.search_name}: {e.error}" for e in entries if e.error)
        raise ModelRetry(msg)

    if len(entries) == 1 and entries[0].overview is not None:
        overview = entries[0].overview
        action = f"Read the search {overview.display_name}"
        result_text = count_noun(
            len(overview.required) + len(overview.optional), "parameter"
        )
    else:
        action = f"Read {count_noun(len(entries), 'search')}"
        result_text = f"{succeeded} of {len(entries)} ready"
    return with_summary(
        SearchOverviewBatchResult(searches=entries),
        action=action,
        result=result_text,
        ctx=ctx,
        status="warn" if succeeded < len(entries) else "ok",
    )


type Phrasings = Annotated[list[str], Field(max_length=8)]


async def get_parameter_options(
    ctx: RunContext[AgentDeps],
    search_name: str,
    parameter_id: str,
    record_type: str | None = None,
    context_values: dict[str, JsonValue] | None = None,
    query: str | Phrasings | None = None,
) -> ToolReturn[GetParameterOptionsResult]:
    """Get detailed parameter info including vocabulary/allowed values.

    For dependent parameters, pass context_values with the parent parameter's
    chosen value to get the refreshed vocabulary.

    Returns a discriminated union:
      - ``ParameterInfo`` (``kind="parameter_info"``) on success.
      - ``ParameterNotOnSearch`` (``kind="parameter_not_on_search"``) when
        ``parameter_id`` does not exist on ``search_name``. The payload
        carries did-you-mean suggestions plus the full valid list; call
        again with one of them.
      - ``ParentContextRequired`` (``kind="parent_context_required"``) when
        the vocabulary depends on parents no value is bound for; call again
        with them in ``context_values``.

    Args:
        ctx: Agent run context.
        search_name: WDK search name (urlSegment).
        parameter_id: Opaque WDK parameter identifier (e.g. ``min_pct_idents``).
            MUST be one of the names returned by ``get_search_overview`` for
            this search; copy verbatim, do not paraphrase.
        record_type: Record type. Auto-resolved from search name if omitted (recommended).
        context_values: Current values of the parent parameters this param
            depends on, for dependent vocab refresh, each in the shape its
            ``statedSchema`` gives. Example: ``{"profileset_generic": "<term>"}``.
            On a filter parameter, you may also pass candidate clauses for
            ``parameter_id`` itself to see how many records or samples they
            select together.
        query: One phrase, or a list of at most eight phrasings of one concept,
            that narrows the vocabulary. Hyphen and space match alike, and a phrase
            also matches its words in any order. For a concept with several
            names pass them all, e.g. ["RNA binding", "RNA recognition", "KH"].
            On a filter parameter, the query also reads the range of up to
            three range facets it names and, when candidate clauses for that
            filter parameter are passed in ``context_values``, returns surviving
            values and counts for up to three matching categorical facets.
    """
    deps = ctx.deps
    explicit, stale = await typed_context_read(
        deps.resolving(),
        search_name,
        context_values or {},
        record_type=record_type,
    )
    stale_names = {refusal.child for refusal in stale}
    raw_self = explicit.get(parameter_id)
    active_filter = raw_self if isinstance(raw_self, FilterValue) else None
    merged = {
        name: value
        for name, value in explicit.items()
        if name != parameter_id and name not in stale_names
    }
    narrowing = VocabNarrowing(query=query)
    try:
        result = await read_parameter_options(
            deps.site_id,
            search_name,
            parameter_id,
            record_type=record_type,
            context_values=merged,
            narrowing=narrowing,
        )
    except SiteSetParameterError as exc:
        msg = f"{exc.detail} Read a parameter the sheet lists."
        raise ModelRetry(msg) from exc
    except UnlistedSearchError as exc:
        msg = (
            f"{exc.detail or exc.title} Find the search's exact name with "
            "search_for_searches."
        )
        raise ModelRetry(msg) from exc
    except ValidationError as exc:
        msg = f"{search_name}: {exc.detail or exc.title}"
        raise ModelRetry(msg) from exc
    match result:
        case ParameterInfo():
            pass
        case ParentContextRequired(parent_parameter_ids=parents):
            return with_summary(
                result,
                action=_options_action(parameter_id, search_name),
                result=f"Needs {joined(parents)} first",
                ctx=ctx,
                status="warn",
            )
        case ParameterNotOnSearch():
            overview = deps.agent_state.get_overview(search_name)
            search_label = (
                overview.display_name
                if overview is not None and overview.display_name.strip()
                else search_name
            )
            detail = (
                f'Assistant requested unknown parameter "{parameter_id}" '
                f"(not on {search_label})"
                if any(ch.isalnum() for ch in parameter_id)
                else f"Assistant requested an invalid parameter name (not on {search_label})"
            )
            return with_summary(
                result,
                action=_options_action(parameter_id, search_name),
                result=detail,
                ctx=ctx,
                status="failed",
            )
    home = await _organism_home(deps, search_name, result)
    filter_note = (
        await filter_selection_note(
            deps.site_id,
            search_name,
            result,
            FilterSelectionQuery(
                active_filter=active_filter,
                parent_context=merged,
                record_type=record_type,
                query=query,
            ),
        )
        if active_filter is not None
        else None
    )
    if stale or home or filter_note:
        notes = [result.note, home, filter_note, *(refusal.detail for refusal in stale)]
        result = result.model_copy(
            update={"note": " ".join(note for note in notes if note)}
        )
    _snapshot_param_vocab(deps, search_name, result)
    if result.vocab_lookup is not None:
        deps.agent_state.record_lookup(
            search_name, parameter_id, result.vocab_lookup, result.vocabulary()
        )
    return with_summary(
        result,
        action=f"Read the options of {result.display_name}",
        result=_options_summary(result),
        ctx=ctx,
        status=_options_status(result),
    )


def _options_action(parameter_id: str, search_name: str) -> str:
    if any(ch.isalnum() for ch in parameter_id):
        return f"Read the options of {parameter_id}"
    return f"Checked parameter options for {search_name}"


async def _organism_home(
    deps: AgentDeps, search_name: str, info: ParameterInfo
) -> str | None:
    lookup = info.vocab_lookup
    if not info.organism_param or lookup is None or lookup.matches:
        return None
    beside = await takes_this_sites_genes(deps.site_id, search_name)
    return await organism_home(deps.site_id, lookup.terms, beside_this_site=beside)


def _has_vocabulary_type(info: ParameterInfo) -> bool:
    return "vocabulary" in info.type


def _options_summary(info: ParameterInfo) -> str:
    counted = _options_count(info)
    if info.not_narrowed is None:
        return counted
    return f"{counted}, not narrowed to its parents"


def _options_count(info: ParameterInfo) -> str:
    if info.allowed_values_total is not None:
        shown = len(info.allowed_values or [])
        return f"{shown} of {info.allowed_values_total} options shown"
    options = len(info.vocabulary())
    if options or _has_vocabulary_type(info):
        return f"{options} options"
    return f"Free-form {info.type}, no vocabulary"


def _options_status(info: ParameterInfo) -> ToolSummaryStatus:
    if info.not_narrowed is not None:
        return "warn"
    if len(info.vocabulary()):
        return "ok"
    return "empty" if _has_vocabulary_type(info) else "ok"


def _snapshot_param_vocab(
    deps: AgentDeps,
    search_name: str,
    info: ParameterInfo,
) -> None:
    overview = deps.agent_state.get_overview(search_name)
    if overview is None:
        return
    snapshot = ParamVocabSnapshot.model_validate(info, from_attributes=True)
    updated_vocab = {**overview.param_vocab, info.name: snapshot}
    updated = overview.model_copy(update={"param_vocab": updated_vocab})
    deps.agent_state.register_search(search_name, updated)
