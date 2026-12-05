"""The tool that reads one gene's record, for the Lead and for a check."""

from __future__ import annotations

from typing import Protocol

from assistant_core.graph.tool_summary import with_summary
from pydantic_ai import RunContext
from pydantic_ai.messages import ToolReturn
from pydantic_ai.tools import ToolDefinition
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.graph.turn_records import ReadRecord, TurnMarkers
from strategist.domain.gene_homes import GENE_RECORD_CLASSES
from strategist.services.gene_records import read
from strategist.services.gene_records.read import GeneRecordSummary
from strategist.services.strategies.record_classes import record_class_names


def _read_record(found: GeneRecordSummary) -> ReadRecord:
    """The record as the turn keeps it: its page, the values a researcher checks,
    and the orthologs of the organism the read asked for."""
    asked = [] if found.ortholog_organism is None else found.orthologs
    return ReadRecord(
        record_id=found.gene_id,
        url=found.record_url,
        product=found.product,
        organism=found.organism,
        gene_name=found.gene_name or "",
        chromosome=found.chromosome or "",
        asked_orthologs=[t for row in asked for t in (row.gene_id, row.organism)],
    )


class GeneRecordReader(Protocol):
    """What a record read needs of its caller: the site and the turn's reads."""

    @property
    def site_id(self) -> str: ...

    @property
    def turn_markers(self) -> TurnMarkers: ...

    def resolving(self) -> ResolveContext: ...


async def genes_are_held(site_id: str) -> bool:
    classes = await record_class_names(site_id)
    return bool(GENE_RECORD_CLASSES & classes.keys())


async def offered_where_genes_are_held(
    ctx: RunContext[GeneRecordReader], tool_def: ToolDefinition
) -> ToolDefinition | None:
    """The record read, offered only on a site that publishes a gene record class."""
    return tool_def if await genes_are_held(ctx.deps.site_id) else None


async def read_gene_record(
    ctx: RunContext[GeneRecordReader],
    gene_id: str,
    ortholog_organism: str | None = None,
) -> ToolReturn[GeneRecordSummary]:
    """Read one gene's record on this site.

    The record is where a fact about a named gene comes from: its product, its
    organism, its exon and transcript counts, its chromosome, the orthologs the
    site lists for it, and the site's own expression summary. Call it before you
    state any of those; the facts beside the reply show the record it read. A
    web page is not a record. ``orthologsShown`` says which rows of the ortholog
    table the answer holds; a gene's ortholog in one organism the table lists is
    read with ``ortholog_organism``, never from the first rows. The Orthologs
    table lists only genomes the gene's own site holds, named in
    ``orthologScope``: a genome another site holds has no row, and a missing
    row there is no evidence of a missing ortholog. Orthology to a genome on
    another site is the gene's OrthoMCL group (``orthologGroup``) and
    membership in an ortholog-pattern step.

    Args:
        gene_id: A gene source id on this site, for example 'PF3D7_1133400'.
        ortholog_organism: The organism, as the ortholog table names it, whose
            every row to read, for example 'Anopheles gambiae PEST'.
    """
    found = await read.read_gene_record(
        ctx.deps.site_id,
        gene_id,
        ortholog_organism=ortholog_organism,
        about=ctx.deps.resolving(),
    )
    ctx.deps.turn_markers.record_read(_read_record(found))
    return with_summary(
        found,
        action=f"Read the gene record of {found.gene_id}",
        result=found.result_line(),
        ctx=ctx,
    )
