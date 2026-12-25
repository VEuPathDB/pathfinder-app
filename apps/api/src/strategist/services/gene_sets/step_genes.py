"""The gene ids a WDK step holds."""

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.domain.search import SearchContext
from veupathdb.errors import DataParsingError, ValidationError
from veupathdb.wdk import (
    StrategyAPI,
    WDKAnswerMeta,
    WDKRecordInstance,
    get_strategy_api,
)
from veupathdb_mcp.catalog import get_search_parameters
from veupathdb_mcp.wdk import step_view_filters

from strategist.platform.config import get_settings
from strategist.services.gene_sets.types import ResultAboveTheCap

# A transcript record names its gene beside its own id. A set holds the gene id.
_GENE_ID_PARTS = ("gene_source_id", "source_id")


class TooManyGenesError(ValidationError):
    def __init__(self, count: int, cap: int) -> None:
        super().__init__(
            title="Too many genes",
            detail=(
                f"It holds {count:,} records, more than the {cap:,} "
                "Strategist reads into one list, so none were read. Use a "
                "smaller step or list, or download the result."
            ),
        )
        self.count = count
        self.cap = cap

    def reason(self) -> ResultAboveTheCap:
        return ResultAboveTheCap(count=self.count, cap=self.cap)


class IncompleteAnswerError(DataParsingError):
    def __init__(self, counted: int, returned: int) -> None:
        super().__init__(
            f"The step answers {counted:,} records but sent {returned:,}, "
            "so none were saved."
        )
        self.counted = counted
        self.returned = returned


def refuse_above_the_cap(count: int) -> None:
    cap = get_settings().step_genes_cap
    if count > cap:
        raise TooManyGenesError(count, cap)


def dedup_ordered(gene_ids: list[str]) -> list[str]:
    """Remove duplicate gene IDs and keep first-seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for gid in gene_ids:
        if gid not in seen:
            seen.add(gid)
            out.append(gid)
    return out


class StepIds(CamelModel):
    """The first gene ids of a step's result, and how many genes it holds."""

    model_config = ConfigDict(frozen=True)

    gene_ids: list[str]
    total: int


def _rows(meta: WDKAnswerMeta, genes: int) -> int:
    for count in (meta.view_total_count, meta.total_count):
        if count is not None:
            return count
    return genes


async def first_step_gene_ids(
    site_id: str, step_id: int, *, limit: int, page_size: int = 1000
) -> StepIds:
    """The first ``limit`` gene ids of a step, read by primary key alone."""
    api = get_strategy_api(site_id)
    view_filters = await step_view_filters(api, step_id)
    ids: list[str] = []
    seen: set[str] = set()
    offset = total = 0
    while len(ids) < limit:
        answer = await api.get_step_records(
            step_id,
            attributes=["primary_key"],
            pagination={"offset": offset, "numRecords": page_size},
            view_filters=view_filters,
        )
        total = answer.meta.records_returned()
        for record in answer.records:
            gene_id = extract_gene_id(record)
            if gene_id and gene_id not in seen:
                seen.add(gene_id)
                ids.append(gene_id)
                if len(ids) >= limit:
                    break
        offset += len(answer.records)
        if not answer.records or offset >= _rows(answer.meta, total):
            break
    return StepIds(gene_ids=ids, total=total)


async def fetch_all_gene_ids(
    api: StrategyAPI,
    step_id: int,
    batch_size: int = 1000,
) -> list[str]:
    """Fetch all gene IDs from a WDK step using paginated standard report."""
    all_ids: list[str] = []
    offset = 0
    view_filters = await step_view_filters(api, step_id)

    while True:
        answer = await api.get_step_answer(
            step_id,
            attributes=["primary_key"],
            pagination={"offset": offset, "numRecords": batch_size},
            view_filters=view_filters,
        )

        records = answer.records
        if not records:
            break
        if offset == 0:
            refuse_above_the_cap(answer.meta.records_returned())

        for record in records:
            gene_id = extract_gene_id(record)
            if gene_id:
                all_ids.append(gene_id)

        offset += len(records)
        if offset >= answer.meta.records_returned():
            break

    return dedup_ordered(all_ids)


def extract_gene_id(record: WDKRecordInstance) -> str | None:
    """The gene id a record's primary key names, or its first part."""
    for name in _GENE_ID_PARTS:
        for part in record.id:
            if part.name == name and part.value:
                return part.value
    if record.id:
        return record.id[0].value or None
    return None


async def bindable_parameter_names(
    site_id: str, *, record_type: str, search_name: str
) -> frozenset[str]:
    """The parameters of a search a researcher sets.

    A parameter the site sets records no choice of the researcher, so a save
    keeps only the bindable ones.
    """
    found = await get_search_parameters(
        SearchContext(site_id=site_id, search_name=search_name, record_type=record_type)
    )
    return frozenset(p.name for p in found.parameters if p.bindable)
