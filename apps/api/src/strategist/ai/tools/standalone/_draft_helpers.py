"""Shared helpers for draft workspace tools."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.strategy import CombineOp, StrategyStepNode
from veupathdb_mcp.catalog import PhyleticSelectionSummary

from strategist.ai.lead.deps import LeadDeps
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.named_value import named_value
from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftFlag,
    DraftSampleRecord,
    DraftStepSummary,
    DraftWorkspace,
    OrganismShare,
)
from strategist.domain.strategy.revision import strategy_revision
from strategist.domain.strategy.value_binding import plain_value
from strategist.domain.strategy.value_text import summarize_list_value
from strategist.domain.unread import Unread
from strategist.services.evidence.comparisons import run_fetch_sample_details
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantSpec
from strategist.services.strategies.turn_genes import genes_of_the_strategy

SAMPLE_LIMIT = 12
MAX_SAMPLE_CAP = 20
SUPPORTED_COMBINE_OPS = frozenset(
    {CombineOp.INTERSECT, CombineOp.UNION, CombineOp.MINUS}
)


class ProbeSearchEntry(CamelModel):
    """Outcome for one search inside a batched ``probe_search`` call."""

    model_config = ConfigDict(frozen=True)

    handle: str | None = None
    label: str
    search_name: str | None = None
    search_display_name: str | None = None
    record_type: str = "transcript"
    parameter_summary: str | None = None
    total_count: int | None = None
    genome_percent: float | None = None
    read_to_cap: bool = False
    effective_params: dict[str, str] = Field(default_factory=dict)
    organisms: list[OrganismShare] = Field(default_factory=list)
    sample_genes: list[DraftSampleRecord] = Field(default_factory=list)
    flags: list[DraftFlag] = Field(default_factory=list)
    held_anchors: list[str] = Field(default_factory=list)
    not_held_anchors: list[str] = Field(default_factory=list)
    unread_anchors: list[str] = Field(default_factory=list)
    phyletic_resolution: PhyleticSelectionSummary | None = None
    error: str | None = None


class DraftOverlap(CamelModel):
    """Pairwise gene set overlap between two probes in one batch."""

    model_config = ConfigDict(frozen=True)

    left_handle: str
    right_handle: str
    overlap_count: int
    only_left_count: int
    only_right_count: int


class ReferenceGeneInput(CamelModel):
    """Named control gene passed to ``probe_search``."""

    model_config = ConfigDict(frozen=True)

    gene_id: str
    name: str | None = None
    role: str | None = None
    required: bool = False


class ReferenceGeneCheck(CamelModel):
    """Resolved metadata for one reference gene checked across a probe batch."""

    model_config = ConfigDict(frozen=True)

    gene_id: str
    name: str | None = None
    role: str | None = None
    required: bool = False


class ProbeBatchResult(CamelModel):
    """Structured result returned by batched ``probe_search``."""

    model_config = ConfigDict(frozen=True)

    probes: list[ProbeSearchEntry]
    overlaps: list[DraftOverlap] = Field(default_factory=list)
    reference_genes: list[ReferenceGeneCheck] = Field(default_factory=list)
    explanation: str | None = None


class CombineFunnelStep(CamelModel):
    """Intermediate count at one input of an n-ary ``combine_drafts`` call."""

    model_config = ConfigDict(frozen=True)

    handle: str
    label: str
    input_count: int
    cumulative_count: int
    kept_percent: float | None = None
    added_count: int | None = None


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
    funnel: list[CombineFunnelStep] = Field(default_factory=list)
    held_anchors: list[str] = Field(default_factory=list)
    not_held_anchors: list[str] = Field(default_factory=list)
    unread_anchors: list[str] = Field(default_factory=list)
    sample_genes: list[DraftSampleRecord] = Field(default_factory=list)
    flags: list[DraftFlag] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CombineSide:
    """Normalized left or right input to a local draft combine."""

    handle: str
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


def check_entry_anchors(
    workspace: DraftWorkspace, handle: str, gene_ids: Sequence[str] | None
) -> tuple[list[str], list[str], list[str]]:
    """Evaluate anchor gene membership against a stored draft entry."""
    if not gene_ids:
        return [], [], []
    entry = require_draft(workspace, handle)
    anchors = list(dict.fromkeys(gene_ids))
    held = [gid for gid in anchors if gid in entry.gene_ids]
    if entry.summary.read_to_cap:
        not_held: list[str] = []
        unread = [gid for gid in anchors if gid not in entry.gene_ids]
    else:
        not_held = [gid for gid in anchors if gid not in entry.gene_ids]
        unread = []
    checked = {**dict.fromkeys(held, True), **dict.fromkeys(not_held, False)}
    if checked:
        workspace.update_anchors(handle, checked)
    return held, not_held, unread


def normalize_combine_op(operator: CombineOp) -> CombineOp:
    if operator == CombineOp.LONLY:
        return CombineOp.MINUS
    if operator in SUPPORTED_COMBINE_OPS:
        return operator
    msg = (
        f"combine_drafts supports INTERSECT, UNION, and MINUS, not "
        f"{operator.value}. Use build_strategy."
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
                f"{operator.value}. Use build_strategy."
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
        msg = "Current strategy has no single root to combine locally; use build_strategy."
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
                "use build_strategy."
            )
            raise ModelRetry(msg)
        case RootGenes(ids=None, total=total):
            msg = (
                f"Current strategy holds {total:,} genes, over the local read cap; "
                "use build_strategy."
            )
            raise ModelRetry(msg)
        case RootGenes(ids=ids):
            return CombineSide(
                handle="current_strategy",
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
            "local read cap; narrow the search or build directly with build_strategy."
        )
        raise ModelRetry(msg)
    return CombineSide(
        handle=entry.summary.handle,
        label=entry.summary.label,
        ast=entry.ast,
        record_keys=entry.record_keys,
        gene_ids=entry.gene_ids,
        samples_by_id=entry.samples_by_id,
        organisms=tuple(o.organism for o in entry.summary.organisms),
        record_type=entry.summary.record_type,
    )


def pairwise_overlaps(entries: list[DraftEntry]) -> list[DraftOverlap]:
    exact = [e for e in entries if not e.summary.read_to_cap]
    overlaps: list[DraftOverlap] = []
    for idx, left in enumerate(exact):
        for right in exact[idx + 1 :]:
            both = len(left.gene_ids & right.gene_ids)
            overlaps.append(
                DraftOverlap(
                    left_handle=left.summary.handle,
                    right_handle=right.summary.handle,
                    overlap_count=both,
                    only_left_count=len(left.gene_ids) - both,
                    only_right_count=len(right.gene_ids) - both,
                )
            )
    return overlaps


_SHOWN_DRAFT_PARAMS = 3


def _human_param_name(name: str) -> str:
    return name.replace("_", " ").strip().capitalize()


def draft_parameter_summary(spec: VariantSpec, probed: ProbedSearch) -> str | None:
    """Concise human-readable parameter summary for the draft rail."""
    items: list[str] = []
    resolution = probed.phyletic_resolution
    if resolution is not None:
        if resolution.included_genome_count > 0:
            items.append(
                f"Included: {resolution.included_genome_count} genomes"
                if len(resolution.included_species_sample) > 1
                else f"Included: {', '.join(resolution.included_species_sample)}"
            )
        if resolution.excluded_genome_count > 0:
            items.append(f"Excluded: {resolution.excluded_genome_count} genomes")
    for name, value in spec.parameters.items():
        if resolution is not None and name in {
            "included_species",
            "excluded_species",
            "profile_pattern",
        }:
            continue
        rendered = plain_value(value).strip()
        if not rendered or rendered.casefold() == "n/a":
            continue
        shown = spec.shown_name(name)
        label = _human_param_name(name) if shown == name else shown
        items.append(named_value(label, summarize_list_value(rendered)))
    if not items:
        return None
    shown_items = items[:_SHOWN_DRAFT_PARAMS]
    rest = len(items) - len(shown_items)
    joined = "; ".join(shown_items)
    return f"{joined}; +{rest} more" if rest > 0 else joined


def store_probed_draft(
    workspace: DraftWorkspace,
    spec: VariantSpec,
    probed: ProbedSearch,
    check_gene_ids: list[str] | None,
) -> tuple[DraftEntry, ProbeSearchEntry]:
    handle = workspace.next_handle()
    param_summary = draft_parameter_summary(spec, probed)
    ast_node = StrategyStepNode(
        id=handle,
        search_name=spec.search_name,
        display_name=spec.label,
        parameters=dict(spec.parameters),
    )
    summary = DraftStepSummary(
        handle=handle,
        kind="leaf",
        label=spec.label,
        search_name=spec.search_name,
        search_display_name=spec.search_display_name,
        record_type=spec.record_type,
        total_count=probed.total_count,
        genome_percent=probed.genome_percent,
        read_to_cap=probed.read_to_cap,
        parameters=probed.effective_params,
        parameter_summary=param_summary,
        flags=probed.flags,
        sample_genes=probed.sample_genes,
        organisms=probed.organisms,
    )
    draft_entry = DraftEntry(
        summary=summary,
        ast=ast_node,
        record_keys=probed.record_keys,
        gene_ids=probed.gene_ids,
        samples_by_id={s.gene_id: s for s in probed.sample_genes},
    )
    workspace.add(draft_entry)
    held, not_held, unread = check_entry_anchors(workspace, handle, check_gene_ids)
    entry = ProbeSearchEntry(
        handle=handle,
        label=spec.label,
        search_name=spec.search_name,
        search_display_name=spec.search_display_name,
        record_type=spec.record_type,
        parameter_summary=param_summary,
        total_count=probed.total_count,
        genome_percent=probed.genome_percent,
        read_to_cap=probed.read_to_cap,
        effective_params=probed.effective_params,
        organisms=probed.organisms,
        sample_genes=probed.sample_genes,
        flags=probed.flags,
        held_anchors=held,
        not_held_anchors=not_held,
        unread_anchors=unread,
        phyletic_resolution=probed.phyletic_resolution,
    )
    return draft_entry, entry


async def resolve_combine_sides(
    ctx: RunContext[LeadDeps], handles: list[str]
) -> list[CombineSide]:
    if len(set(handles)) != len(handles):
        msg = "Cannot combine a draft with itself; pass distinct handles."
        raise ModelRetry(msg)
    if "current_strategy" in handles[1:]:
        msg = '"current_strategy" may only appear as the first handle in handles.'
        raise ModelRetry(msg)
    sides: list[CombineSide] = []
    for index, handle in enumerate(handles):
        if index == 0 and handle == "current_strategy":
            sides.append(await current_strategy_side(ctx))
        else:
            sides.append(draft_side(require_draft(ctx.deps.drafts, handle)))
    return sides
