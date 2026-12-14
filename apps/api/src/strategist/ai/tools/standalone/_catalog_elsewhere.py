"""Other sites' experiments beside the own-site searches: shown, read, never bound."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from assistant_core.graph.tool_summary import with_summary
from assistant_core.platform.logging import get_logger
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import JSONObject
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.wdk import get_site
from veupathdb_mcp import catalog
from veupathdb_mcp.catalog import ExperimentMatch, UnknownExperimentError
from veupathdb_mcp.embeddings import SemanticIndexUnavailableError

from strategist.ai.graph.runtime import AgentDeps
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.unread import INDEX_DOWN, Unread
from strategist.services.site_routes import site_route_sentence
from strategist.services.strategies.organism_elsewhere import transform_reach
from strategist.services.strategies.record_classes import input_classes

logger = get_logger(__name__)

# The gene record type, and the parameter a gene search names its organism in.
_ORGANISM = "organism"
# A card lists this many of the searches it feeds on its own site.
_SEARCHES_SHOWN = 6


class _OtherSiteExperiment(CamelModel):
    site: str
    dataset_id: str
    similarity: float
    line: str
    name: str = ""
    organism: str = ""
    assay: str = ""
    attribution: str = ""


class _OtherSites(CamelModel):
    note: str
    experiments: list[_OtherSiteExperiment]


def with_other_sites(
    own: list[JSONObject],
    elsewhere: Sequence[ExperimentMatch] | Unread,
    shown: Collection[str],
    site_id: str,
) -> list[JSONObject]:
    """The own-site answer unchanged, and the unseen other-site entries after it,
    or the note that other sites were not read."""
    match elsewhere:
        case Unread(reason=reason):
            unread = _OtherSites(
                note=f"Other sites not read: {reason}.", experiments=[]
            )
            return [*own, {"otherSites": unread.model_dump(by_alias=True)}]
        case _:
            pass
    seen = set(shown)
    unseen: list[_OtherSiteExperiment] = []
    for match in elsewhere:
        card = match.card
        if card.dataset_id in seen:
            continue
        seen.add(card.dataset_id)
        unseen.append(
            _OtherSiteExperiment(
                site=card.site_id,
                dataset_id=card.dataset_id,
                similarity=round(match.similarity, 2),
                line=card.model_copy(update={"site_id": ""}).line(),
                name=card.name,
                organism=card.organism,
                assay=card.assay,
                attribution=card.attribution,
            )
        )
    if not unseen:
        return own
    block = _OtherSites(
        note=(
            "Datasets on other VEuPathDB sites (for reference or orthology context). "
            f"None can be bound on {site_id}. Each one's condition, stage or "
            f"organism can be named in a search on {site_id}."
        ),
        experiments=unseen,
    )
    return [*own, {"otherSites": block.model_dump(by_alias=True)}]


async def rank_other_sites(
    ctx: RunContext[AgentDeps], query: str
) -> list[ExperimentMatch] | Unread:
    """Other sites' experiments closest to the query, or why they were not read."""
    try:
        return await catalog.rank_experiments_elsewhere(ctx.deps.site_id, query)
    except SemanticIndexUnavailableError as exc:
        logger.warning("Other sites' experiments were not ranked", error=str(exc))
        return INDEX_DOWN


async def _transform_reach(site_id: str) -> str:
    for listed in await catalog.get_raw_searches(site_id, TRANSCRIPT_RECORD_CLASS):
        if (
            TRANSCRIPT_RECORD_CLASS in input_classes(listed)
            and _ORGANISM in listed.param_names
        ):
            definition = await catalog.read_search_definition(
                site_id, TRANSCRIPT_RECORD_CLASS, listed.url_segment
            )
            return transform_reach(definition, _ORGANISM, site_id)
    return f"No transform on {get_site(site_id).name} names an organism."


async def _orthology_route(site_id: str, held_on: str) -> str:
    route = site_route_sentence(site_id, [held_on], organisms=2)
    return f"{await _transform_reach(site_id)} {route}"


class ExperimentRead(CamelModel):
    """Another site's experiment, what it feeds there, and how its genes reach here."""

    site: str
    dataset_id: str
    name: str
    organism: str
    assay: str
    attribution: str
    summary: str
    pmids: list[str]
    record_url: str
    searches: list[str]
    where_they_run: str
    orthology: str


async def read_experiment(
    ctx: RunContext[AgentDeps], dataset_id: str
) -> ToolReturn[ExperimentRead]:
    """Read one experiment another VEuPathDB site holds.

    search_for_searches shows other sites' experiments in its otherSites entry.
    The card names the condition, the stage, the organism and the publications,
    which may name a search on this site. Its record URL and PMIDs may be cited
    in why.sources. Its searches run on its own site and are never bound here.

    Args:
        ctx: Agent run context.
        dataset_id: The dataset id of one experiment in the otherSites entry of
            search_for_searches.
    """
    elsewhere = ctx.deps.agent_state.elsewhere
    site_id = ctx.deps.site_id
    shown = elsewhere.get(dataset_id)
    if shown is None:
        where = (
            f"Read one of: {', '.join(elsewhere)}."
            if elsewhere
            else "search_for_searches shows other sites' experiments in its "
            "otherSites entry."
        )
        msg = f"{dataset_id} is not an experiment this pass showed. {where}"
        raise ModelRetry(msg)
    try:
        card = await catalog.read_experiment(shown.site_id, dataset_id)
    except UnknownExperimentError as exc:
        msg = (
            f"{exc.site_id} no longer holds {exc.dataset_id}, so it cannot be read. "
            f"Go on with the searches on {site_id}."
        )
        raise ModelRetry(msg) from exc
    except SemanticIndexUnavailableError as exc:
        msg = (
            f"The experiment store does not answer now, so {dataset_id} cannot be "
            f"read. Go on with the searches on {site_id}."
        )
        raise ModelRetry(msg) from exc
    markers = ctx.deps.turn_markers
    for reference in (card.record_url, *card.pmids):
        markers.record_retrieved_source(reference)
    read = ExperimentRead(
        site=card.site_id,
        dataset_id=card.dataset_id,
        name=card.name,
        organism=card.organism,
        assay=card.assay,
        attribution=card.attribution,
        summary=card.summary,
        pmids=card.pmids,
        record_url=card.record_url,
        searches=card.searches[:_SEARCHES_SHOWN],
        where_they_run=(
            f"These searches run on {get_site(card.site_id).name}, "
            f"not on {get_site(site_id).name}."
        ),
        orthology=await _orthology_route(site_id, card.site_id),
    )
    return with_summary(
        read, action=f"Read the dataset {card.name}", result=card.line(), ctx=ctx
    )
