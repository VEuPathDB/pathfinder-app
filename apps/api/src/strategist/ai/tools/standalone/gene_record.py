"""Shared gene-record availability checks and TurnMarkers helper."""

from __future__ import annotations

from typing import Protocol

from pydantic_ai import RunContext
from pydantic_ai.tools import ToolDefinition
from veupathdb_mcp.catalog import ResolveContext

from strategist.ai.graph.turn_records import ReadRecord, TurnMarkers
from strategist.domain.gene_homes import GENE_RECORD_CLASSES
from strategist.services.gene_records.read import GeneRecordSummary
from strategist.services.strategies.record_classes import record_class_names


def to_read_record(found: GeneRecordSummary) -> ReadRecord:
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
    """The gene read tool, offered only on a site that publishes a gene record class."""
    return tool_def if await genes_are_held(ctx.deps.site_id) else None
