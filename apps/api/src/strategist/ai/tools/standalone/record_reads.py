"""Consolidated column-listing and record/step reading tools."""

from __future__ import annotations

from typing import Annotated, Protocol

from assistant_core.capabilities.refused_calls import CallRefused
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import JSONObject
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.wdk import list_sites
from veupathdb_mcp import catalog, records
from veupathdb_mcp.embeddings import SemanticIndexUnavailableError
from veupathdb_mcp.records import (
    ColumnMatch,
    RecordColumns,
    SearchTable,
    TableRequest,
    TableRow,
    UnreadableRecordError,
)
from veupathdb_mcp.wdk import StepColumn

from strategist.ai.capabilities.site_reads import read_in_time
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._draft_staging import stage_draft_for_sandbox
from strategist.ai.tools.standalone._result_models import MAX_SAMPLE_LIMIT
from strategist.ai.tools.standalone._result_step import (
    columns_named_or_retried,
    held_result_step,
    result_named,
)
from strategist.ai.tools.standalone._step_read import held_wdk_step
from strategist.ai.tools.standalone.results import READ_DEADLINE_SECONDS, named_or_root
from strategist.ai.tools.standalone.sandbox_staging import (
    StagedTableResult,
    stage_table_for_sandbox,
)
from strategist.ai.tools.standalone.step_ids import (
    StepGeneIds,
    StepMembership,
    read_step_ids_summary,
)
from strategist.domain.column_reach import ColumnReach, TransformReach
from strategist.domain.count_words import counted_records
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.read_facts import ReadFact, ReadRow
from strategist.domain.record_page import ListedRecord
from strategist.domain.reply_note import is_record_id
from strategist.domain.unread import INDEX_DOWN
from strategist.services.experiment.step_tally import countable_columns, step_reach
from strategist.services.export.step_report import StepRows, read_step_rows
from strategist.services.record_pages import record_page_url
from strategist.services.site_routes import portal_site_id

COLUMN_PAGE = 100

_COLUMNS_NOTE = (
    "Columns and tables of records that are not genes, nearest the query. A "
    "genome fact such as a gene count or a BUSCO score is one of these. "
    "list_columns names the searches that return the record, and "
    "read_records reads the column with request and site_id when it names another site."
)


class StepColumnPage(CamelModel):
    wdk_step_id: int
    record_type: str
    search_name: str
    total: int
    matched: int
    countable: int
    offset: int
    columns: list[StepColumn]
    reach: ColumnReach
    transforms: list[TransformReach]


class RecordReader(Protocol):
    @property
    def site_id(self) -> str: ...

    @property
    def turn_markers(self) -> TurnMarkers: ...


def _site(
    ctx: RunContext[RecordReader] | RunContext[LeadDeps], site_id: str | None
) -> str:
    named = site_id or ctx.deps.site_id
    served = sorted(site.id for site in list_sites())
    if named not in served:
        msg = f"site_id {named!r} is not a site this deployment reads: {served}."
        raise CallRefused(msg)
    return named


def _matches(column: StepColumn, name: str, countable_only: bool) -> bool:
    if countable_only and not column.countable:
        return False
    needle = name.casefold()
    return needle in column.name.casefold() or needle in column.display_name.casefold()


def _page_line(page: StepColumnPage) -> str:
    line = (
        "0 matching columns"
        if page.total == 0
        else f"{page.countable:,} of {page.total:,} columns can be counted"
    )
    reaching = [t for t in page.transforms if t.countable]
    if not reaching:
        return line
    named = ", ".join(f"{t.search_name} to {t.record_type}" for t in reaching)
    return f"{line}; a transform reaches countable columns: {named}"


async def list_columns(
    ctx: RunContext[LeadDeps],
    *,
    wdk_step_id: int | None = None,
    record_type: str | None = None,
    site_id: str | None = None,
    name: str = "",
    countable_only: bool = False,
    offset: Annotated[int, Field(ge=0)] = 0,
) -> ToolReturn[StepColumnPage | RecordColumns]:
    """List columns and tables of a built strategy step or a site record type. Read-only.

    Pass either ``wdk_step_id`` (for the columns of a built gene/transcript step,
    including search-specific columns and countable flags) OR ``record_type``
    (for a non-gene record type such as ``'organism'`` or ``'dataset'``; gene
    record types like ``'transcript'`` or ``'gene'`` are refused and must be
    read via ``wdk_step_id``).

    Args:
        wdk_step_id: WDK step ID of a built step in this strategy.
        record_type: Non-gene record type name (e.g. ``'organism'``,
            ``'dataset'``); never pass ``'transcript'`` or ``'gene'``.
        site_id: Optional site override for ``record_type`` reads.
        name: Filter ``wdk_step_id`` columns by substring (case-insensitive).
        countable_only: For ``wdk_step_id``, list only countable columns.
        offset: For ``wdk_step_id``, pagination offset (100 per page).
    """
    if wdk_step_id is not None and record_type is not None:
        msg = "Pass either wdk_step_id or record_type, not both."
        raise ModelRetry(msg)
    if wdk_step_id is not None:
        session = ctx.deps.strategy_session
        held_wdk_step(session, wdk_step_id)
        listed = await countable_columns(session.site_id, wdk_step_id)
        matching = [c for c in listed.columns if _matches(c, name, countable_only)]
        own = [c for c in listed.columns if c.countable]
        fallback_own = not name or (countable_only and len(own) <= COLUMN_PAGE)
        shown = matching if matching or not fallback_own else own
        countable = sum(c.countable for c in shown)
        markers = ctx.deps.state.turn_markers
        reached = (
            None
            if own
            else await step_reach(session.site_id, listed, len(markers.tallies))
        )
        page = StepColumnPage(
            wdk_step_id=wdk_step_id,
            record_type=listed.record_type,
            search_name=listed.search_name,
            total=len(shown),
            matched=len(matching),
            countable=countable,
            offset=offset,
            columns=shown[offset : offset + COLUMN_PAGE],
            reach="step" if reached is None else reached.reach,
            transforms=[] if reached is None else reached.transforms,
        )
        return with_summary(
            page,
            action="Read the columns of a step",
            result=_page_line(page),
            ctx=ctx,
        )
    if record_type is not None:
        site = _site(ctx, site_id)
        try:
            listed_rec = await records.record_columns(site, record_type)
        except UnreadableRecordError as exc:
            raise CallRefused(str(exc)) from exc
        shown_text = (
            f"{count_noun(len(listed_rec.columns), 'column')}, "
            f"{count_noun(len(listed_rec.tables), 'table')}"
        )
        where = "" if site == ctx.deps.site_id else f" on {site}"
        return with_summary(
            listed_rec,
            action=f"Read the columns of {record_type}{where}",
            result=shown_text,
            ctx=ctx,
        )
    msg = "Pass either wdk_step_id or record_type to list columns."
    raise ModelRetry(msg)


def _row_record(table: SearchTable, row: TableRow) -> ListedRecord | None:
    if table.table is not None or not is_record_id(row.record_id):
        return None
    url = record_page_url(table.site_id, table.record_type, "/".join(row.key))
    return ListedRecord(record_id=row.record_id, url=url)


def _row_fact(table: SearchTable, row: TableRow) -> ReadFact:
    columns = table.columns if table.table is None else table.columns[1:]
    title = row.record if table.table is None else row.values[table.columns[0].name]
    return ReadFact(
        title=title,
        rows=[
            ReadRow(label=c.display_name, value=row.values[c.name])
            for c in columns
            if row.values[c.name] != title
        ],
        record=_row_record(table, row),
    )


def _table_facts(table: SearchTable) -> list[ReadFact]:
    heading = ReadFact(
        title=table.search_display_name,
        rows=[ReadRow(label="Rows", value=table.note)],
    )
    return [heading, *(_row_fact(table, row) for row in table.rows)]


async def _stage_draft_return(
    ctx: RunContext[LeadDeps],
    *,
    draft_handle: str,
    columns: list[str] | None,
    to_sandbox: bool,
    conflicts: tuple[object, ...],
) -> ToolReturn[
    StepRows | StepGeneIds | StepMembership | SearchTable | StagedTableResult
]:
    if not to_sandbox:
        msg = "draft_handle requires to_sandbox=True."
        raise ModelRetry(msg)
    if any(v is not None and v is not False for v in conflicts):
        msg = (
            "Do not mix draft_handle with step, request, ids_only, gene_ids, or limit."
        )
        raise ModelRetry(msg)
    staged = await stage_draft_for_sandbox(
        ctx, draft_handle=draft_handle, columns=columns or ()
    )
    return with_summary(
        staged,
        action=f"Staged draft {draft_handle} for Python",
        result=f"{staged.row_count:,} rows ({staged.byte_size:,} B)",
        ctx=ctx,
        status="warn" if staged.truncated else "ok",
    )


async def read_records(
    ctx: RunContext[LeadDeps],
    *,
    wdk_step_id: int | None = None,
    columns: list[str] | None = None,
    ids_only: bool = False,
    gene_ids: list[str] | None = None,
    limit: Annotated[int | None, Field(ge=1, le=MAX_SAMPLE_LIMIT)] = None,
    request: TableRequest | None = None,
    site_id: str | None = None,
    draft_handle: str | None = None,
    to_sandbox: bool = False,
) -> ToolReturn[
    StepRows | StepGeneIds | StepMembership | SearchTable | StagedTableResult
]:
    """Read records or IDs from a strategy step, or read a standalone non-gene table. Read-only.

    Default (no ``request``): reads the table or IDs of a built step (defaults to
    the strategy's root step). Pass ``columns`` to include specific site columns,
    ``ids_only=True`` (with optional ``limit``) for gene IDs only, or ``gene_ids``
    to check whether specific genes appear in the step. Pass ``request`` (without
    ``wdk_step_id``/``columns``/``ids_only``/``gene_ids``) to read a standalone
    non-gene search table such as ``organism`` genome stats or the ``dataset``
    catalog (``recordType="dataset"``, ``searchName="AllDatasets"`` or
    ``"DatasetsByText"``). When asked about a specific component site from
    VEuPathDB, pass ``site_id`` (e.g. ``"hostdb"``) so ``AllDatasets`` reads
    that site's full catalog instead of hitting the all-sites scan cap.

    Args:
        wdk_step_id: Built WDK step ID; omit for the strategy's root step.
        columns: Specific columns to read (from ``list_columns``) in table mode.
        ids_only: Return only record IDs (no columns) for the step.
        gene_ids: Check membership of these gene IDs inside the step.
        limit: Max sampled IDs when ``ids_only=True``.
        request: Standalone non-gene search table query (``TableRequest``).
        site_id: Optional site ID when reading a standalone ``request`` table.
        draft_handle: Uncommitted draft handle (e.g. ``'d1'``) to stage into Python
            (requires ``to_sandbox=True``; omit ``columns`` for zero-WDK IDs).
        to_sandbox: Stage the full table (up to 100 columns, 20 MiB/file, 50 MiB/turn)
            as a TSV file mounted in Python code execution instead of returning inline
            rows. OpenAI and Anthropic only.
    """
    if draft_handle is not None:
        return await _stage_draft_return(
            ctx,
            draft_handle=draft_handle,
            columns=columns,
            to_sandbox=to_sandbox,
            conflicts=(wdk_step_id, request, ids_only, gene_ids, limit),
        )
    if to_sandbox:
        if ids_only or gene_ids is not None:
            msg = "Do not combine to_sandbox=True with ids_only or gene_ids."
            raise ModelRetry(msg)
        if request is not None:
            if wdk_step_id is not None or limit is not None:
                msg = "Do not mix standalone request with wdk_step_id or limit."
                raise ModelRetry(msg)
            site = _site(ctx, site_id)
            staged = await stage_table_for_sandbox(
                ctx,
                site_id=site,
                request=request,
                columns=columns or request.columns,
            )
            where = "" if site == ctx.deps.site_id else f" on {site}"
            return with_summary(
                staged,
                action=f"Staged {request.search_name}{where} for Python",
                result=f"{staged.row_count:,} rows ({staged.byte_size:,} B)",
                ctx=ctx,
                status="warn" if staged.truncated else "ok",
            )
        step = held_result_step(ctx, wdk_step_id)
        staged = await stage_table_for_sandbox(
            ctx,
            site_id=ctx.deps.site_id,
            wdk_step_id=step,
            columns=columns or (),
        )
        return with_summary(
            staged,
            action=f"Staged {result_named(ctx.deps.strategy_session, step)} for Python",
            result=f"{staged.row_count:,} rows ({staged.byte_size:,} B)",
            ctx=ctx,
            status="warn" if staged.truncated else "ok",
        )

    if request is not None:
        if any(
            v is not None and v is not False
            for v in (wdk_step_id, columns, ids_only, gene_ids, limit)
        ):
            msg = "Do not mix standalone request with step-reading options."
            raise ModelRetry(msg)
        site = _site(ctx, site_id)
        try:
            table = await records.read_search_table(site, request)
        except UnreadableRecordError as exc:
            raise CallRefused(str(exc)) from exc
        ctx.deps.turn_markers.record_table_read(_table_facts(table))
        where = "" if site == ctx.deps.site_id else f" on {site}"
        return with_summary(
            table,
            action=f"Read {table.search_display_name}{where}",
            result=f"{count_noun(len(table.rows), 'row')} of {table.matched_rows}",
            ctx=ctx,
        )

    if ids_only or gene_ids is not None:
        target = named_or_root(ctx.deps.strategy_session.sync_state, wdk_step_id)
        payload, action, result, status = await read_step_ids_summary(
            ctx, target, limit=limit, gene_ids=gene_ids
        )
        return with_summary(
            payload, action=action, result=result, ctx=ctx, status=status
        )

    step = held_result_step(ctx, wdk_step_id)
    with columns_named_or_retried():
        step_table = await read_in_time(
            "read_records",
            f"step {step}",
            lambda: read_step_rows(ctx.deps.site_id, step, columns or ()),
            budget_seconds=READ_DEADLINE_SECONDS,
        )
    ctx.deps.turn_markers.record_listed_genes(step, step_table.gene_ids)
    return with_summary(
        step_table,
        action=f"Read the table of {result_named(ctx.deps.strategy_session, step)}",
        result=(
            f"{len(step_table.rows):,} of "
            f"{counted_records(step_table.total, step_table.record_class)}"
        ),
        ctx=ctx,
        status="ok" if step_table.rows else "empty",
    )


async def _column_sites(site_id: str) -> list[str]:
    held = {info.name for info in await catalog.get_record_types(site_id)}
    portal = portal_site_id()
    return (
        [site_id]
        if TRANSCRIPT_RECORD_CLASS in held or site_id == portal
        else [site_id, portal]
    )


async def record_columns_block(site_id: str, query: str) -> JSONObject | None:
    found: list[ColumnMatch] = []
    try:
        for site in await _column_sites(site_id):
            found.extend(await records.rank_record_columns(site, query))
    except SemanticIndexUnavailableError:
        note = f"Record columns not read: {INDEX_DOWN.reason}."
        return {"recordColumns": {"note": note, "columns": []}}
    if not found:
        return None
    return {
        "recordColumns": {
            "note": _COLUMNS_NOTE,
            "columns": [match.model_dump(by_alias=True) for match in found],
        }
    }


__all__ = [
    "COLUMN_PAGE",
    "RecordReader",
    "StepColumnPage",
    "list_columns",
    "read_records",
    "record_columns_block",
]
