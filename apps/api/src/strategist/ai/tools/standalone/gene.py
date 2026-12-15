"""Consolidated batch gene lookup, record inspection, and expression tool."""

from __future__ import annotations

import asyncio
from typing import Annotated, Literal

from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb.errors import ValidationError, VEuPathDBError
from veupathdb_mcp.gene_lookup import GeneSearchResult, lookup_genes_by_text
from veupathdb_mcp.wdk import GeneExpressionSummary, get_gene_expression_summary

from strategist.ai.tools.standalone.gene_record import (
    GeneRecordReader,
    to_read_record,
)
from strategist.domain.refusal import Check, RefusalKey
from strategist.platform.library_refusals import library_problems
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.gene_records import read
from strategist.services.gene_records.read import GeneRecordSummary

_MAX_BATCH_GENES = 25


class GeneReadEntry(CamelModel):
    """Result for one requested gene ID inside ``read_genes``."""

    model_config = ConfigDict(frozen=True)

    gene_id: str
    record: GeneRecordSummary | None = None
    expression: GeneExpressionSummary | None = None
    error: str | None = None


class ReadGenesResult(CamelModel):
    """Unified output of ``read_genes`` for ID lookups or free-text queries."""

    model_config = ConfigDict(frozen=True)

    mode: Literal["lookup", "records"]
    search: GeneSearchResult | None = None
    records: list[GeneReadEntry] = Field(default_factory=list)


async def _fetch_one_gene(
    ctx: RunContext[GeneRecordReader],
    gene_id: str,
    *,
    ortholog_organism: str | None,
    include_expression: bool,
) -> GeneReadEntry:
    try:
        found = await read.read_gene_record(
            ctx.deps.site_id,
            gene_id,
            ortholog_organism=ortholog_organism,
            about=ctx.deps.resolving(),
        )
    except (ModelRetry, VEuPathDBError, OSError) as exc:
        return GeneReadEntry(gene_id=gene_id, error=str(exc))

    ctx.deps.turn_markers.record_read(to_read_record(found))
    expression: GeneExpressionSummary | None = None
    if include_expression:
        try:
            expression = await get_gene_expression_summary(
                ctx.deps.site_id, found.gene_id
            )
        except (VEuPathDBError, OSError) as exc:
            return GeneReadEntry(gene_id=gene_id, record=found, error=str(exc))
    return GeneReadEntry(gene_id=found.gene_id, record=found, expression=expression)


async def _read_records_batch(
    ctx: RunContext[GeneRecordReader],
    gene_ids: list[str],
    *,
    ortholog_organism: str | None,
    include_expression: bool,
) -> ToolReturn[ReadGenesResult]:
    unique_ids = list(dict.fromkeys(gene_ids))
    entries = list(
        await asyncio.gather(
            *(
                _fetch_one_gene(
                    ctx,
                    gid,
                    ortholog_organism=ortholog_organism,
                    include_expression=include_expression,
                )
                for gid in unique_ids
            )
        )
    )
    ok_entries = [entry for entry in entries if entry.record is not None]
    if not ok_entries:
        errors = "; ".join(f"{e.gene_id}: {e.error}" for e in entries if e.error)
        msg = f"None of the requested genes could be read: {errors}."
        raise ModelRetry(msg)

    action = (
        f"Read {ok_entries[0].gene_id}"
        if len(unique_ids) == 1
        else f"Read {count_noun(len(unique_ids), 'gene')}"
    )
    summary_line = (
        ok_entries[0].record.result_line()
        if len(ok_entries) == 1 and ok_entries[0].record is not None
        else f"{len(ok_entries)} of {len(entries)} read"
    )
    return with_summary(
        ReadGenesResult(mode="records", records=entries),
        action=action,
        result=summary_line,
        ctx=ctx,
        status="warn" if len(ok_entries) < len(entries) else "ok",
    )


async def read_genes(
    ctx: RunContext[GeneRecordReader],
    *,
    gene_ids: Annotated[list[str], Field(min_length=1, max_length=_MAX_BATCH_GENES)]
    | None = None,
    query: str | None = None,
    organism: str | None = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    include_expression: bool = False,
    ortholog_organism: str | None = None,
) -> ToolReturn[ReadGenesResult]:
    """Read gene records (by 1 to 25 gene IDs) or look up genes by symbol/text. Read-only.

    Pass ``gene_ids`` to read gene records (product, organism, chromosome,
    exons, orthologs); set ``include_expression=True`` to include each gene's
    AI expression summary in the same call. Pass ``query`` (without
    ``gene_ids``) to resolve gene names, symbols, or keywords to VEuPathDB IDs.

    Args:
        gene_ids: 1 to 25 gene IDs on this site, e.g. ``['PF3D7_1133400']``.
        query: Free-text gene lookup query (e.g. ``'PfAP2-G'`` or ``'Pfs25'``).
        organism: Optional exact organism/strain name on this site (for example,
            ``'Plasmodium falciparum 3D7'``), or omit to search across organisms.
        limit: Max search hits when ``query`` is used (default 10, max 50).
        include_expression: Also fetch the site's cached expression summary
            for each gene in ``gene_ids``.
        ortholog_organism: Optional target organism name to inspect ortholog rows
            on each returned gene record.
    """
    if gene_ids is not None and query is not None:
        msg = "Pass either gene_ids or query, not both."
        raise ModelRetry(msg)
    if gene_ids is not None:
        return await _read_records_batch(
            ctx,
            gene_ids,
            ortholog_organism=ortholog_organism,
            include_expression=include_expression,
        )
    if not query:
        msg = "Pass gene_ids (1-25 IDs) to read records or query to look up genes."
        raise ModelRetry(msg)
    try:
        found = await lookup_genes_by_text(
            ctx.deps.site_id,
            query,
            organism=organism,
            limit=max(1, min(limit, 50)),
            about=ctx.deps.resolving(),
        )
    except ValidationError as exc:
        raise ProblemsRefusal(
            library_problems(exc, RefusalKey(check=Check.STATED_VALUE)),
            "Nothing was read.",
        ) from exc
    return with_summary(
        ReadGenesResult(mode="lookup", search=found),
        action=f"Looked up genes for {query}",
        result=count_noun(found.total_count, "gene"),
        ctx=ctx,
        status="ok" if found.total_count else "empty",
    )


__all__ = ["GeneReadEntry", "ReadGenesResult", "read_genes"]
