"""Shared helpers for draft workspace tools."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.strategy import CombineOp, StrategyStepNode

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftFlag,
    DraftSampleRecord,
    DraftWorkspace,
    OrganismShare,
)
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.unread import Unread
from strategist.services.evidence.comparisons import run_fetch_sample_details
from strategist.services.strategies.turn_genes import genes_of_the_strategy

SAMPLE_LIMIT = 12
SUPPORTED_COMBINE_OPS = frozenset(
    {CombineOp.INTERSECT, CombineOp.UNION, CombineOp.MINUS}
)


class ProbeSearchResult(CamelModel):
    """Structured result returned by ``probe_search``."""

    model_config = ConfigDict(frozen=True)

    handle: str
    label: str
    total_count: int
    genome_percent: float | None = None
    read_to_cap: bool = False
    effective_params: dict[str, str] = Field(default_factory=dict)
    organisms: list[OrganismShare] = Field(default_factory=list)
    sample_genes: list[DraftSampleRecord] = Field(default_factory=list)
    flags: list[DraftFlag] = Field(default_factory=list)


class CombineDraftsResult(CamelModel):
    """Structured result returned by ``combine_drafts``."""

    model_config = ConfigDict(frozen=True)

    handle: str
    label: str
    operator: CombineOp
    handles: list[str]
    input_counts: list[int]
    combined_count: int
    kept_percent: float | None = None
    added_count: int | None = None
    sample_genes: list[DraftSampleRecord] = Field(default_factory=list)
    flags: list[DraftFlag] = Field(default_factory=list)


class InspectDraftResult(CamelModel):
    """Structured result returned by ``inspect_draft``."""

    model_config = ConfigDict(frozen=True)

    handle: str
    label: str
    total_count: int | None = None
    read_to_cap: bool = False
    held_anchors: list[str] = Field(default_factory=list)
    not_held_anchors: list[str] = Field(default_factory=list)
    unread_anchors: list[str] = Field(default_factory=list)
    sample_genes: list[DraftSampleRecord] = Field(default_factory=list)
    flags: list[DraftFlag] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CombineSide:
    """Normalized left or right input to a local draft combine."""

    label: str
    ast: StrategyStepNode
    record_keys: frozenset[tuple[str, ...]]
    gene_ids: frozenset[str]
    samples_by_id: Mapping[str, DraftSampleRecord]
    organisms: tuple[str, ...]
    record_type: str


def valid_handles(workspace: DraftWorkspace) -> str:
    return ", ".join(workspace.order) or "none"


def require_draft(workspace: DraftWorkspace, handle: str) -> DraftEntry:
    entry = workspace.get(handle)
    if entry is None:
        msg = (
            f"Unknown draft handle {handle!r}. Valid draft handles: "
            f"{valid_handles(workspace)}."
        )
        raise ModelRetry(msg)
    return entry


def normalize_combine_op(operator: CombineOp) -> CombineOp:
    if operator == CombineOp.LONLY:
        return CombineOp.MINUS
    if operator in SUPPORTED_COMBINE_OPS:
        return operator
    msg = (
        f"combine_drafts supports INTERSECT, UNION, and MINUS, not "
        f"{operator.value}. Use build_strategy or apply_operations."
    )
    raise ModelRetry(msg)


def set_combine[T](
    operator: CombineOp, left: frozenset[T], right: frozenset[T]
) -> frozenset[T]:
    match operator:
        case CombineOp.INTERSECT:
            return left & right
        case CombineOp.UNION:
            return left | right
        case CombineOp.MINUS:
            return left - right
        case _:
            msg = (
                f"combine_drafts supports INTERSECT, UNION, and MINUS, not "
                f"{operator.value}. Use build_strategy or apply_operations."
            )
            raise ModelRetry(msg)


async def fetch_samples(
    site_id: str,
    record_type: str,
    gene_ids: Sequence[str],
    *,
    extra_columns: Sequence[str] = (),
) -> dict[str, DraftSampleRecord]:
    fetched: dict[str, DraftSampleRecord] = {}
    for start in range(0, len(gene_ids), SAMPLE_LIMIT):
        batch = gene_ids[start : start + SAMPLE_LIMIT]
        for record in await run_fetch_sample_details(
            site_id, record_type, batch, extra_columns=extra_columns
        ):
            fetched[record.gene_id] = record
    return fetched


async def current_strategy_side(ctx: RunContext[LeadDeps]) -> CombineSide:
    session = ctx.deps.strategy_session
    graph = session.get_graph(None)
    if graph is None or not graph.steps:
        msg = (
            "No strategy exists on the site yet. Probe two searches or use "
            "build_strategy."
        )
        raise ModelRetry(msg)
    root_ast = graph.to_strategy_ast(sync_state=session.sync_state)
    if root_ast is None or ctx.deps.conversation_id is None:
        msg = (
            "Current strategy has no single root to combine locally; use "
            "apply_operations or build_strategy."
        )
        raise ModelRetry(msg)
    genes = await genes_of_the_strategy(
        ctx.deps.runtime.db_session_factory,
        conversation_id=ctx.deps.conversation_id,
        site_id=ctx.deps.site_id,
        revision=strategy_revision(root_ast),
    )
    match genes:
        case Unread(reason=detail):
            msg = (
                f"Current strategy genes could not be read locally ({detail}); "
                "use apply_operations or build_strategy."
            )
            raise ModelRetry(msg)
        case RootGenes(ids=None, total=total):
            msg = (
                f"Current strategy holds {total:,} genes, over the local read cap; "
                "use apply_operations or build_strategy."
            )
            raise ModelRetry(msg)
        case RootGenes(ids=ids):
            return CombineSide(
                label=graph.name or "Current strategy",
                ast=root_ast.root,
                record_keys=frozenset(),
                gene_ids=frozenset(ids or ()),
                samples_by_id={},
                organisms=(),
                record_type=root_ast.record_type or TRANSCRIPT_RECORD_CLASS,
            )


def draft_side(entry: DraftEntry) -> CombineSide:
    if entry.summary.read_to_cap:
        msg = (
            f"Draft {entry.summary.handle!r} ({entry.summary.label}) exceeded the "
            "local read cap; narrow the search or build directly with "
            "build_strategy or apply_operations."
        )
        raise ModelRetry(msg)
    return CombineSide(
        label=entry.summary.label,
        ast=entry.ast,
        record_keys=entry.record_keys,
        gene_ids=entry.gene_ids,
        samples_by_id=entry.samples_by_id,
        organisms=tuple(o.organism for o in entry.summary.organisms),
        record_type=entry.summary.record_type,
    )
