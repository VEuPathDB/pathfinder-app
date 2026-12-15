"""In-memory reuse and deduplicated batch execution of probed leaf drafts."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode
from veupathdb.errors import VEuPathDBError, WDKError

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone._draft_helpers import (
    ProbeSearchEntry,
    check_entry_anchors,
    store_probed_draft,
)
from strategist.domain.gene_homes import TRANSCRIPT_RECORD_CLASS
from strategist.domain.strategy.draft import DraftEntry, DraftWorkspace
from strategist.domain.strategy.revision import strategy_revision
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec

_HTTP_BAD_REQUEST = 400
_HTTP_UNPROCESSABLE = 422
_HTTP_SERVER_ERROR = 500
_SHOWN_BATCH_ENTRIES = 3

BuildSearchFn = Callable[..., Awaitable[VariantSpec]]
RunProbeFn = Callable[..., Awaitable[ProbedSearch]]


@dataclass(frozen=True, slots=True)
class _ProbedItem:
    spec: VariantSpec
    probed: ProbedSearch


@dataclass(frozen=True, slots=True)
class _ReusedProbe:
    entry: DraftEntry


@dataclass(frozen=True, slots=True)
class _FailedProbe:
    error: str
    exc: Exception


def leaf_spec_revision(spec: VariantSpec) -> str:
    """Canonical revision fingerprint for one leaf search specification."""
    return strategy_revision(
        StrategyAst(
            record_type=spec.record_type,
            root=StrategyStepNode(
                id="_probe",
                search_name=spec.search_name,
                display_name=spec.label,
                parameters=dict(spec.parameters),
            ),
        )
    )


def find_matching_leaf_draft(
    workspace: DraftWorkspace, spec: VariantSpec
) -> DraftEntry | None:
    """Return an existing leaf draft matching ``spec``'s search and parameters."""
    target_rev = leaf_spec_revision(spec)
    for handle in workspace.order:
        entry = workspace.get(handle)
        if entry is None or entry.summary.kind != "leaf":
            continue
        entry_rev = strategy_revision(
            StrategyAst(record_type=entry.summary.record_type, root=entry.ast)
        )
        if entry_rev == target_rev:
            return entry
    return None


def can_reuse_probed_draft(
    entry: DraftEntry,
    *,
    sample_limit: int,
    extra_columns: tuple[str, ...],
) -> bool:
    """Return True when ``entry`` satisfies the requested sample and column needs."""
    if extra_columns:
        return False
    total = entry.summary.total_count
    stored = len(entry.summary.sample_genes)
    return sample_limit <= stored or (total is not None and stored >= total)


def reuse_probed_draft(
    workspace: DraftWorkspace,
    entry: DraftEntry,
    check_gene_ids: list[str] | None,
) -> tuple[DraftEntry, ProbeSearchEntry]:
    """Re-evaluate ``check_gene_ids`` against an existing draft without re-probing."""
    handle = entry.summary.handle
    held, not_held, unread = check_entry_anchors(workspace, handle, check_gene_ids)
    updated = workspace.get(handle) or entry
    summary = updated.summary
    return updated, ProbeSearchEntry(
        handle=handle,
        label=summary.label,
        search_name=summary.search_name,
        search_display_name=summary.search_display_name,
        record_type=summary.record_type,
        parameter_summary=summary.parameter_summary,
        total_count=summary.total_count,
        genome_percent=summary.genome_percent,
        read_to_cap=summary.read_to_cap,
        effective_params=summary.parameters,
        organisms=summary.organisms,
        sample_genes=summary.sample_genes,
        flags=summary.flags,
        held_anchors=held,
        not_held_anchors=not_held,
        unread_anchors=unread,
    )


def batch_probe_result_line(entries: Sequence[ProbeSearchEntry]) -> str:
    """Compact summary line for a multi-search probe batch."""
    parts: list[str] = []
    for entry in entries[:_SHOWN_BATCH_ENTRIES]:
        shown = entry.search_display_name or entry.label
        if entry.total_count is None:
            parts.append(f"{shown}: failed")
        else:
            parts.append(f"{shown}: {entry.total_count:,}")
    extra = len(entries) - len(parts)
    if extra > 0:
        parts.append(f"+{extra} more")
    return ", ".join(parts)


async def _resolve_probe_spec(
    ctx: RunContext[LeadDeps],
    search: VariantInput,
    *,
    build_fn: BuildSearchFn,
    sample_limit: int,
    extra_columns: tuple[str, ...],
) -> VariantSpec | _ReusedProbe | _FailedProbe:
    try:
        spec = await build_fn(ctx, search, record_type=TRANSCRIPT_RECORD_CLASS)
    except WDKError as exc:
        if exc.status in {_HTTP_BAD_REQUEST, _HTTP_UNPROCESSABLE}:
            return _FailedProbe(error=str(exc), exc=exc)
        raise
    except (ModelRetry, VEuPathDBError) as exc:
        return _FailedProbe(error=str(exc), exc=exc)
    existing = find_matching_leaf_draft(ctx.deps.drafts, spec)
    if existing is not None and can_reuse_probed_draft(
        existing, sample_limit=sample_limit, extra_columns=extra_columns
    ):
        return _ReusedProbe(entry=existing)
    return spec


async def _execute_probe_spec(
    ctx: RunContext[LeadDeps],
    spec: VariantSpec,
    *,
    probe_fn: RunProbeFn,
    sample_limit: int,
    extra_columns: tuple[str, ...],
) -> _ProbedItem | _FailedProbe:
    try:
        probed = await probe_fn(
            ctx.deps.site_id,
            spec,
            sample_limit=sample_limit,
            extra_columns=extra_columns,
        )
    except WDKError as exc:
        if exc.status in {_HTTP_BAD_REQUEST, _HTTP_UNPROCESSABLE}:
            return _FailedProbe(error=str(exc), exc=exc)
        if exc.status == _HTTP_SERVER_ERROR:
            return _FailedProbe(
                error=(
                    f"Temporary probe failed on the site (HTTP {exc.status}); "
                    "materialize this search with build_strategy instead of "
                    "retrying probe_search."
                ),
                exc=exc,
            )
        raise
    except (ModelRetry, VEuPathDBError) as exc:
        return _FailedProbe(error=str(exc), exc=exc)
    return _ProbedItem(spec=spec, probed=probed)


def _materialize_probe_outcome(
    ctx: RunContext[LeadDeps],
    outcome: _ProbedItem | _ReusedProbe,
    *,
    check_gene_ids: list[str] | None,
    sample_limit: int,
    extra_columns: tuple[str, ...],
) -> tuple[DraftEntry, ProbeSearchEntry]:
    if isinstance(outcome, _ReusedProbe):
        return reuse_probed_draft(ctx.deps.drafts, outcome.entry, check_gene_ids)
    prior = find_matching_leaf_draft(ctx.deps.drafts, outcome.spec)
    if prior is not None and can_reuse_probed_draft(
        prior, sample_limit=sample_limit, extra_columns=extra_columns
    ):
        return reuse_probed_draft(ctx.deps.drafts, prior, check_gene_ids)
    return store_probed_draft(
        ctx.deps.drafts, outcome.spec, outcome.probed, check_gene_ids
    )


async def run_deduped_probe_batch(
    ctx: RunContext[LeadDeps],
    searches: Sequence[VariantInput],
    *,
    build_fn: BuildSearchFn,
    probe_fn: RunProbeFn,
    extra_columns: tuple[str, ...],
    check_gene_ids: list[str] | None,
    sample_limit: int,
) -> tuple[list[ProbeSearchEntry], list[DraftEntry], str | None]:
    """Resolve, deduplicate, execute, and materialize one ``probe_search`` batch."""
    resolved = await asyncio.gather(
        *(
            _resolve_probe_spec(
                ctx,
                search,
                build_fn=build_fn,
                sample_limit=sample_limit,
                extra_columns=extra_columns,
            )
            for search in searches
        )
    )
    unique_specs: dict[str, VariantSpec] = {}
    for item in resolved:
        if isinstance(item, VariantSpec):
            rev = leaf_spec_revision(item)
            if rev not in unique_specs:
                unique_specs[rev] = item
    executed = await asyncio.gather(
        *(
            _execute_probe_spec(
                ctx,
                spec,
                probe_fn=probe_fn,
                sample_limit=sample_limit,
                extra_columns=extra_columns,
            )
            for spec in unique_specs.values()
        )
    )
    by_rev = dict(zip(unique_specs.keys(), executed, strict=True))

    entries: list[ProbeSearchEntry] = []
    stored_entries: list[DraftEntry] = []
    failed_probes: list[_FailedProbe] = []
    last_handle: str | None = None
    for search, item in zip(searches, resolved, strict=True):
        outcome = (
            by_rev[leaf_spec_revision(item)] if isinstance(item, VariantSpec) else item
        )
        if isinstance(outcome, _FailedProbe):
            failed_probes.append(outcome)
            entries.append(ProbeSearchEntry(label=search.label, error=outcome.error))
            continue
        draft_entry, entry = _materialize_probe_outcome(
            ctx,
            outcome,
            check_gene_ids=check_gene_ids,
            sample_limit=sample_limit,
            extra_columns=extra_columns,
        )
        last_handle = draft_entry.summary.handle
        stored_entries.append(draft_entry)
        entries.append(entry)

    if not stored_entries:
        if len(failed_probes) == 1 and isinstance(
            failed_probes[0].exc, ProblemsRefusal
        ):
            raise failed_probes[0].exc
        errors = "; ".join(f"{e.label}: {e.error}" for e in entries if e.error)
        raise ModelRetry(errors)

    return entries, stored_entries, last_handle
