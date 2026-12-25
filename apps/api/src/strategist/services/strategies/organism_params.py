"""The parameter each search of a site marks as its organism, and the organisms of
the dataset a step runs on, read from the catalog."""

from __future__ import annotations

import asyncio
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from assistant_core.platform.logging import get_logger
from veupathdb.domain.parameters import ParamValue, StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, walk
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import (
    EDA_DATASET_ID_PARAM,
    dataset_organisms,
    list_organisms,
    organism_parameter,
    read_search_definition,
    study_organisms,
)

from strategist.domain.strategy.named_taxa import (
    organism_trees,
)
from strategist.domain.strategy.organism_scope import (
    NAMES_ONLY,
    SiteTaxa,
)
from strategist.domain.strategy.validate import first_cross_organism_refusal
from strategist.services.strategies.record_classes import search_record_types

logger = get_logger(__name__)
_ORG_CONCURRENCY = 4


async def _one_organism_param(
    site_id: str, search_name: str, listed_under: str, sem: asyncio.Semaphore
) -> tuple[str, str] | None:
    async with sem:
        try:
            marked = await organism_parameter(site_id, listed_under, search_name)
        except (VEuPathDBError, OSError) as exc:
            logger.warning(
                "organism parameter unreadable",
                search_name=search_name,
                error=str(exc),
            )
            return None
    return None if marked is None else (search_name, marked)


async def organism_parameters(
    site_id: str, search_names: Collection[str]
) -> dict[str, str]:
    """Each search the catalog reads that marks an organism parameter, and its name,
    each read under the record type the catalog lists it under.

    A search the catalog does not list, or cannot read, names none, so a check
    that reads the map abstains on it.
    """
    listed = await search_record_types(site_id, search_names)
    if not listed:
        return {}
    sem = asyncio.Semaphore(_ORG_CONCURRENCY)
    results = await asyncio.gather(
        *(
            _one_organism_param(site_id, name, under, sem)
            for name, under in sorted(listed.items())
        )
    )
    return {
        name: marked for item in results if item is not None for name, marked in (item,)
    }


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


async def _one_step_dataset_organisms(
    site_id: str, node: StrategyStepNode, sem: asyncio.Semaphore
) -> tuple[str, frozenset[str]] | None:
    async with sem:
        organisms = await step_dataset_organisms(
            site_id, node.search_name, node.parameters
        )
    return (node.id, frozenset(organisms)) if organisms else None


async def tree_dataset_organisms(
    site_id: str, root: StrategyStepNode, organism_params: Mapping[str, str]
) -> dict[str, frozenset[str]]:
    """The organisms of the dataset each step of a tree runs on, by step id, for
    the steps whose search marks no organism parameter. A tree that reads no
    organism reads nothing."""
    nodes = walk(root)
    if not _reads_an_organism(nodes):
        return {}
    targets = [
        node
        for node in nodes
        if node.infer_kind() != "combine" and node.search_name not in organism_params
    ]
    if not targets:
        return {}
    sem = asyncio.Semaphore(_ORG_CONCURRENCY)
    results = await asyncio.gather(
        *(_one_step_dataset_organisms(site_id, node, sem) for node in targets)
    )
    return {sid: orgs for item in results if item is not None for sid, orgs in (item,)}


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
            taxa.update(tree)
    return taxa


async def _one_definition(
    site_id: str, search_name: str, listed_under: str, sem: asyncio.Semaphore
) -> tuple[str, WDKSearch | None]:
    async with sem:
        try:
            return search_name, await read_search_definition(
                site_id, listed_under, search_name
            )
        except (VEuPathDBError, OSError) as exc:
            logger.warning(
                "organism tree unreadable", search_name=search_name, error=str(exc)
            )
            return search_name, None


async def organism_taxa(site_id: str, organism_params: Mapping[str, str]) -> SiteTaxa:
    """The organisms under each entry of the organism tree of every marked search.

    When a search the catalog does not list or cannot read leaves a tree unread,
    the organisms the site lists are read too, so an entry neither names is known
    to be unplaced.
    """
    definitions: dict[str, WDKSearch] = {}
    listed = await search_record_types(site_id, organism_params)
    unread = set(organism_params) - set(listed)
    if listed:
        sem = asyncio.Semaphore(_ORG_CONCURRENCY)
        results = await asyncio.gather(
            *(
                _one_definition(site_id, name, under, sem)
                for name, under in sorted(listed.items())
            )
        )
        for search_name, definition in results:
            if definition is None:
                unread.add(search_name)
            else:
                definitions[search_name] = definition
    taxa = sheet_taxa(definitions, organism_params)
    if not unread:
        return SiteTaxa(under=taxa)
    return SiteTaxa(under=taxa, listed=frozenset(await _site_organisms(site_id)))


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
