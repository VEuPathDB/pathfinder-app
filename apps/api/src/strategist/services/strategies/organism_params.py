"""The parameter each search of a site marks as its organism, and the organisms of
the dataset a step runs on, read from the catalog."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from assistant_core.platform.logging import get_logger
from veupathdb.domain.parameters import ParamValue, StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, walk
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import (
    EDA_DATASET_ID_PARAM,
    TAXON_SEARCH,
    dataset_organisms,
    list_organisms,
    organism_parameter,
    ortho_taxonomy,
    read_search_definition,
    study_organisms,
)

from strategist.domain.strategy.named_taxa import (
    OrganismTree,
    SiteOrganisms,
    organism_trees,
    phyletic_organism_tree,
)
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.organism_remedy import (
    ORTHOLOGY_TRANSFORM,
    OrthologyReach,
    without_carried,
)
from strategist.domain.strategy.organism_scope import (
    NAMES_ONLY,
    SiteTaxa,
    dataset_organisms_of,
    organism_params_of,
)
from strategist.domain.strategy.orthology import stated_steps
from strategist.domain.strategy.validate import first_cross_organism_refusal
from strategist.services.strategies.record_classes import search_record_types
from strategist.services.strategies.sheet_params import (
    published_parameters_of_searches,
)

logger = get_logger(__name__)


async def organism_parameters(
    site_id: str, search_names: Collection[str]
) -> dict[str, str]:
    """Each search the catalog reads that marks an organism parameter, and its name,
    each read under the record type the catalog lists it under.

    A search the catalog does not list, or cannot read, names none, so a check
    that reads the map abstains on it.
    """
    marks: dict[str, str] = {}
    listed = await search_record_types(site_id, search_names)
    for search_name, listed_under in sorted(listed.items()):
        try:
            marked = await organism_parameter(site_id, listed_under, search_name)
        except (VEuPathDBError, OSError) as exc:
            logger.warning(
                "organism parameter unreadable",
                search_name=search_name,
                error=str(exc),
            )
            continue
        if marked is not None:
            marks[search_name] = marked
    return marks


async def step_dataset_organisms(
    site_id: str, search_name: str, parameters: Mapping[str, ParamValue]
) -> list[str]:
    """The organisms of the dataset a step runs on: its study's when a parameter
    names one, else those of the one dataset that names its search."""
    match parameters.get(EDA_DATASET_ID_PARAM):
        case StringValue(value=study) if study:
            return await study_organisms(site_id, study)
        case _:
            return await dataset_organisms(site_id, search_name)


def _reads_an_organism(nodes: list[StrategyStepNode]) -> bool:
    """Only an INTERSECT or a transform reads an organism."""
    return any(
        node.operator is CombineOp.INTERSECT or node.infer_kind() == "transform"
        for node in nodes
    )


async def tree_dataset_organisms(
    site_id: str, root: StrategyStepNode, organism_params: Mapping[str, str]
) -> dict[str, frozenset[str]]:
    """The organisms of the dataset each step of a tree runs on, by step id, for
    the steps whose search marks no organism parameter. A tree that reads no
    organism reads nothing."""
    nodes = walk(root)
    if not _reads_an_organism(nodes):
        return {}
    found: dict[str, frozenset[str]] = {}
    for node in nodes:
        if node.infer_kind() == "combine" or node.search_name in organism_params:
            continue
        organisms = await step_dataset_organisms(
            site_id, node.search_name, node.parameters
        )
        if organisms:
            found[node.id] = frozenset(organisms)
    return found


async def tree_organism_parameters(
    site_id: str, root: StrategyStepNode
) -> dict[str, str]:
    """The organism parameter of every search a step tree runs.

    Only an INTERSECT or a transform reads an organism, so a tree with neither
    reads nothing.
    """
    nodes = walk(root)
    if not _reads_an_organism(nodes):
        return {}
    return await organism_parameters(
        site_id,
        [node.search_name for node in nodes if node.infer_kind() != "combine"],
    )


def sheet_taxa(
    sheets: Mapping[str, WDKSearch], organism_params: Mapping[str, str]
) -> dict[str, frozenset[str]]:
    taxa: dict[str, frozenset[str]] = {}
    for search_name, param in sorted(organism_params.items()):
        if search_name not in sheets:
            continue
        tree = organism_trees(sheets[search_name]).get(param)
        if tree is not None:
            taxa.update(tree.parents)
    return taxa


async def organism_taxa(site_id: str, organism_params: Mapping[str, str]) -> SiteTaxa:
    """The organisms under each entry of the organism tree of every marked search.

    When a search the catalog does not list or cannot read leaves a tree unread,
    the organisms the site lists are read too, so an entry neither names is known
    to be unplaced.
    """
    definitions: dict[str, WDKSearch] = {}
    listed = await search_record_types(site_id, organism_params)
    unread = set(organism_params) - set(listed)
    for search_name, listed_under in sorted(listed.items()):
        try:
            definitions[search_name] = await read_search_definition(
                site_id, listed_under, search_name
            )
        except (VEuPathDBError, OSError) as exc:
            logger.warning(
                "organism tree unreadable", search_name=search_name, error=str(exc)
            )
            unread.add(search_name)
            continue
    taxa = sheet_taxa(definitions, organism_params)
    if not unread:
        return SiteTaxa(under=taxa)
    return SiteTaxa(under=taxa, listed=frozenset(await _site_organisms(site_id)))


async def site_organism_tree(site_id: str) -> OrganismTree | None:
    listed = await search_record_types(site_id, [TAXON_SEARCH])
    if TAXON_SEARCH not in listed:
        return None
    definition = await read_search_definition(
        site_id, listed[TAXON_SEARCH], TAXON_SEARCH
    )
    return next(iter(organism_trees(definition).values()), None)


async def listed_organisms(site_id: str) -> SiteOrganisms:
    tree = await site_organism_tree(site_id)
    if tree is None:
        taxonomy = await ortho_taxonomy(site_id)
        tree = None if taxonomy is None else phyletic_organism_tree(taxonomy)
    return SiteOrganisms(
        entries=await list_organisms(site_id), taxa=[] if tree is None else tree.taxa
    )


async def _site_organisms(site_id: str) -> list[str]:
    try:
        return await list_organisms(site_id)
    except (VEuPathDBError, OSError) as exc:
        logger.warning("site organisms unreadable", site_id=site_id, error=str(exc))
        return []


@dataclass(frozen=True)
class TreeOrganisms:
    marks: dict[str, str]
    datasets: dict[str, frozenset[str]]
    taxa: SiteTaxa

    def refusal(self, root: StrategyStepNode) -> str | None:
        return first_cross_organism_refusal(
            root, self.marks, self.datasets, taxa=self.taxa
        )


async def tree_organisms(site_id: str, root: StrategyStepNode) -> TreeOrganisms:
    return await marked_tree_organisms(
        site_id, root, await tree_organism_parameters(site_id, root)
    )


async def marked_tree_organisms(
    site_id: str, root: StrategyStepNode, marks: dict[str, str]
) -> TreeOrganisms:
    datasets = await tree_dataset_organisms(site_id, root, marks)
    taxa = await tree_taxa(site_id, root, marks, datasets)
    return TreeOrganisms(marks=marks, datasets=datasets, taxa=taxa)


async def tree_cross_organism_refusal(
    site_id: str, root: StrategyStepNode
) -> str | None:
    """Why the first INTERSECT of the tree can never meet, or None when each one
    can or a scope is unknown. The organism tree is read only when two scopes
    differ by name."""
    return (await tree_organisms(site_id, root)).refusal(root)


async def tree_taxa(
    site_id: str,
    root: StrategyStepNode,
    organism_params: Mapping[str, str],
    dataset_organisms: Mapping[str, frozenset[str]],
) -> SiteTaxa:
    """The organisms under each entry of the organism trees a tree reads, or none
    when no INTERSECT of the tree joins two scopes that differ by name."""
    if first_cross_organism_refusal(root, organism_params, dataset_organisms) is None:
        return NAMES_ONLY
    return await organism_taxa(site_id, organism_params)


async def refreshed_reach(
    site_id: str, spec: OperationalSpec, held: OrthologyReach
) -> OrthologyReach:
    bare = without_carried(spec)
    steps = stated_steps(bare)
    marks = organism_params_of(bare.criteria)
    datasets = dataset_organisms_of(bare.criteria)
    if steps is None or first_cross_organism_refusal(steps, marks, datasets) is None:
        return held
    sheets = await published_parameters_of_searches(
        site_id=site_id, search_names=[ORTHOLOGY_TRANSFORM]
    )
    return OrthologyReach(
        taxa=await organism_taxa(site_id, marks),
        sheet=sheets.get(ORTHOLOGY_TRANSFORM, []),
    )
