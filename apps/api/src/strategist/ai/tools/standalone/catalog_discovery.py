"""Catalog inspection tools: search overview and parameter vocabularies.

Tools that take an opaque identifier (search name, parameter id) raise
``ModelRetry`` with did-you-mean candidates so the model corrects itself in
the same step.
"""

from assistant_core.graph.stream_events import ToolSummaryStatus
from assistant_core.graph.tool_summary import count_noun, with_summary
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import ValidationError
from veupathdb_mcp.catalog import (
    GetParameterOptionsResult,
    ParameterInfo,
    ParameterNotOnSearch,
    ParentContextRequired,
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
from strategist.domain.unread import Unread
from strategist.services.strategies.organism_elsewhere import (
    organism_home,
    takes_this_sites_genes,
)


async def get_search_overview(
    ctx: RunContext[AgentDeps],
    search_name: str,
    record_type: str | None = None,
) -> ToolReturn[SearchOverviewResult]:
    """Get a high-level overview of a search: description, parameters (required/optional), and dependencies.

    MUST be called before creating a step with this search -- it registers the
    search in the discovery gate and caches the parameter schema.

    Args:
        ctx: Agent run context.
        search_name: WDK search name (urlSegment), e.g. 'GenesByText'.
        record_type: Record type. Auto-resolved from search name if omitted (recommended).
    """
    deps = ctx.deps
    try:
        inspection = await inspect_search(
            deps.site_id,
            search_name,
            record_type=record_type,
            query=deps.agent_state.goal,
        )
    except UnknownSearchError as exc:
        raise ModelRetry(exc.guidance) from exc

    register_search(deps.agent_state, inspection.definition, inspection.record_type)

    overview = inspection.overview
    return with_summary(
        overview,
        action=f"Read the search {overview.display_name}",
        result=count_noun(len(overview.required) + len(overview.optional), "parameter"),
        ctx=ctx,
    )


async def get_parameter_options(
    ctx: RunContext[AgentDeps],
    search_name: str,
    parameter_id: str,
    record_type: str | None = None,
    context_values: dict[str, JsonValue] | None = None,
    query: str | list[str] | None = None,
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
        query: One phrase, or a list of the phrasings of one concept, that
            narrows the vocabulary. Hyphen and space match alike, and a phrase
            also matches its words in any order. For a concept with several
            names pass them all, e.g. ["RNA binding", "RNA recognition", "KH"].
            On a filter parameter, the query also reads the range of up to
            three range facets it names; a facet it does not name shows no
            range.
    """
    deps = ctx.deps
    explicit, stale = await typed_context_read(
        deps.resolving(),
        search_name,
        context_values or {},
        record_type=record_type,
    )
    stale_names = {refusal.child for refusal in stale}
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
                action=f"Read the options of {parameter_id}",
                result=f"Needs {joined(parents)} first",
                ctx=ctx,
                status="warn",
            )
        case ParameterNotOnSearch():
            return with_summary(
                result,
                action=f"Read the options of {parameter_id}",
                result=f"Not a parameter of {search_name}",
                ctx=ctx,
                status="warn",
            )
    home = await _organism_home(deps, search_name, result)
    if stale or home:
        notes = [result.note, home, *(refusal.detail for refusal in stale)]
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


async def _organism_home(
    deps: AgentDeps, search_name: str, info: ParameterInfo
) -> str | None:
    lookup = info.vocab_lookup
    if not info.organism_param or lookup is None or lookup.matches:
        return None
    beside = await takes_this_sites_genes(deps.site_id, search_name)
    for term in lookup.terms:
        match await organism_home(deps.site_id, term, beside_this_site=beside):
            case str() as sentence:
                return sentence
            case Unread(reason=reason):
                return f"Which site holds {term} was not read: {reason}."
            case None:
                pass
    return None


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
