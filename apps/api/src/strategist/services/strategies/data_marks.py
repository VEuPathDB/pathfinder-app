"""What the site says each criterion of a spec runs on: the type of the upload it
reads, the assay of the dataset record its study or its search names, and the
species and organism trees its sheet draws."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence

from assistant_core.platform.logging import get_logger
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.errors import VEuPathDBError
from veupathdb.wdk import EDA_USER_DATASET_PREFIX, WDKSearch
from veupathdb_mcp.catalog import (
    dataset_assay,
    phyletic_tree_for_search,
    study_assay,
)

from strategist.domain.strategy.data_marks import DataMarks
from strategist.domain.strategy.genome_group import INCLUDED_SPECIES
from strategist.domain.strategy.operational_spec import Criterion, OperationalSpec
from strategist.domain.strategy.organism_scope import organism_params_of
from strategist.domain.unread import Unread
from strategist.services.strategies.bound_uploads import (
    upload_params_of,
    uploads_the_specs_run_on,
)
from strategist.services.strategies.organism_params import sheet_taxa
from strategist.services.strategies.search_sheets import search_definitions
from strategist.services.strategies.user_dataset_searches import OwnedUpload

logger = get_logger(__name__)


def _curated_studies(criteria: Sequence[Criterion]) -> list[str]:
    studies = (c.analysis.dataset_id for c in criteria if c.analysis is not None)
    return sorted(
        {study for study in studies if not study.startswith(EDA_USER_DATASET_PREFIX)}
    )


def _upload_type(upload: OwnedUpload | Unread) -> str | Unread:
    match upload:
        case Unread():
            return upload
        case OwnedUpload(type_name=type_name):
            return type_name


type _AssayRead = Callable[[str, str], Awaitable[str | None]]


async def _assays(
    site_id: str, keys: Sequence[str], read: _AssayRead
) -> dict[str, str | Unread]:
    marks: dict[str, str | Unread] = {}
    failed: Unread | None = None
    for key in keys:
        if failed is not None:
            marks[key] = failed
            continue
        try:
            assay = await read(site_id, key)
        except (VEuPathDBError, OSError) as exc:
            logger.warning("catalog marks unreadable", site_id=site_id, error=str(exc))
            failed = Unread(reason=f"the site's catalog did not answer: {exc}")
            marks[key] = failed
            continue
        if assay is not None:
            marks[key] = assay
    return marks


async def _profile_trees(
    site_id: str, criteria: Sequence[Criterion], sheets: dict[str, WDKSearch]
) -> dict[str, PhyleticTree]:
    profiles = {
        c.search_name
        for c in criteria
        if INCLUDED_SPECIES in c.resolved_params and c.search_name in sheets
    }
    trees: dict[str, PhyleticTree] = {}
    for name in sorted(profiles):
        tree = await phyletic_tree_for_search(site_id, sheets[name])
        if tree is not None:
            trees[name] = tree
    return trees


async def read_data_marks(
    site_id: str, specs: Sequence[OperationalSpec | None]
) -> DataMarks:
    """The marks of every criterion of the specs, with the uploads they read.

    A search or a study whose catalog read fails is marked unread, and a search
    whose sheet was not read draws no tree.
    """
    sheets: dict[str, WDKSearch] = {}
    for spec in specs:
        sheets |= await search_definitions(site_id, spec)
    uploads = await uploads_the_specs_run_on(site_id, specs, sheets)
    criteria = [c for spec in specs if spec is not None for c in spec.criteria]
    searches = sorted({c.search_name for c in criteria if c.search_name})
    return DataMarks(
        uploads={i: _upload_type(u) for i, u in uploads.items()},
        upload_params=upload_params_of(sheets),
        searches=await _assays(site_id, searches, dataset_assay),
        studies=await _assays(site_id, _curated_studies(criteria), study_assay),
        read_for=frozenset(searches),
        trees=await _profile_trees(site_id, criteria, sheets),
        organisms_under=sheet_taxa(sheets, organism_params_of(criteria)),
    )
