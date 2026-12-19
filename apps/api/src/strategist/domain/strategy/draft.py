"""Pure domain models, sanity flag calculators, and in-memory workspace for
uncommitted draft strategies."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, walk

type DraftFlagKind = Literal[
    "empty_result",
    "no_op_filter",
    "disjoint_organisms",
    "multi_organism_spread",
    "near_whole_genome",
    "read_cap_exceeded",
    "count_drift",
    "no_anchors_held",
    "required_anchor_dropped",
]

_NEAR_WHOLE_GENOME_PERCENT = 85.0
_MAX_UNCONSTRAINED_ORGANISMS = 3
_NO_OP_INTERSECT_RETENTION = 0.98


class DraftFlag(CamelModel):
    """A deterministic warning or error attached to a drafted step."""

    model_config = ConfigDict(frozen=True)

    kind: DraftFlagKind
    severity: Literal["warn", "error"]
    message: str


class DraftSampleRecord(CamelModel):
    """One sample gene record shown on a drafted step."""

    model_config = ConfigDict(frozen=True)

    gene_id: str
    gene_name: str | None = None
    product: str | None = None
    organism: str | None = None
    extra: dict[str, str] = Field(default_factory=dict)


class OrganismShare(CamelModel):
    """Record count attributed to one organism in a drafted step."""

    model_config = ConfigDict(frozen=True)

    organism: str
    count: int


class DraftStepSummary(CamelModel):
    """Serializable summary of one drafted leaf or combine step."""

    model_config = ConfigDict(frozen=True)

    handle: str
    kind: Literal["leaf", "combine"]
    label: str
    search_name: str | None = None
    search_display_name: str | None = None
    record_type: str = "transcript"
    operator: CombineOp | None = None
    left_handle: str | None = None
    right_handle: str | None = None
    input_handles: list[str] = Field(default_factory=list)
    total_count: int | None = None
    genome_percent: float | None = None
    read_to_cap: bool = False
    parameters: dict[str, str] = Field(default_factory=dict)
    parameter_summary: str | None = None
    kept_percent: float | None = None
    added_count: int | None = None
    flags: list[DraftFlag] = Field(default_factory=list)
    sample_genes: list[DraftSampleRecord] = Field(default_factory=list)
    organisms: list[OrganismShare] = Field(default_factory=list)
    checked_anchors: dict[str, bool] = Field(default_factory=dict)


class DraftSnapshot(CamelModel):
    """Serializable view of the turn's drafted steps and commit state."""

    model_config = ConfigDict(frozen=True)

    steps: list[DraftStepSummary] = Field(default_factory=list)
    active_handle: str | None = None
    committed: bool = False


def leaf_sanity_flags(
    *,
    total_count: int,
    genome_percent: float | None,
    organisms: Sequence[OrganismShare],
    read_to_cap: bool,
    expected_single_organism: bool,
) -> list[DraftFlag]:
    """Compute deterministic sanity flags for a probed leaf search."""
    flags: list[DraftFlag] = []
    if total_count == 0:
        flags.append(
            DraftFlag(
                kind="empty_result",
                severity="error",
                message="Search returned 0 records.",
            )
        )
    if genome_percent is not None and genome_percent >= _NEAR_WHOLE_GENOME_PERCENT:
        flags.append(
            DraftFlag(
                kind="near_whole_genome",
                severity="warn",
                message=f"Result covers {genome_percent:.1f}% of the genome.",
            )
        )
    if (expected_single_organism and len(organisms) > 1) or len(
        organisms
    ) > _MAX_UNCONSTRAINED_ORGANISMS:
        flags.append(
            DraftFlag(
                kind="multi_organism_spread",
                severity="warn",
                message=f"Result spans {len(organisms)} organisms.",
            )
        )
    if read_to_cap:
        flags.append(
            DraftFlag(
                kind="read_cap_exceeded",
                severity="warn",
                message=(
                    "Result exceeded the read cap; exact set operations require "
                    "a committed step."
                ),
            )
        )
    return flags


def combine_sanity_flags(
    *,
    operator: CombineOp,
    left_count: int,
    right_count: int,
    combined_count: int,
    left_organisms: Sequence[str],
    right_organisms: Sequence[str],
) -> list[DraftFlag]:
    """Compute deterministic sanity flags for a combined draft step."""
    flags: list[DraftFlag] = []
    if combined_count == 0:
        if (
            operator == CombineOp.INTERSECT
            and left_organisms
            and right_organisms
            and set(left_organisms).isdisjoint(right_organisms)
        ):
            flags.append(
                DraftFlag(
                    kind="disjoint_organisms",
                    severity="error",
                    message=(
                        f"Intersection is empty ({left_count:,} vs {right_count:,}) "
                        "because the two inputs hold disjoint organisms."
                    ),
                )
            )
        else:
            flags.append(
                DraftFlag(
                    kind="empty_result",
                    severity="error",
                    message=(
                        f"Combined result is empty ({left_count:,} {operator.value} "
                        f"{right_count:,})."
                    ),
                )
            )
        return flags

    if (
        operator == CombineOp.INTERSECT
        and left_count > 0
        and (combined_count / left_count) >= _NO_OP_INTERSECT_RETENTION
    ):
        pct = (combined_count / left_count) * 100.0
        flags.append(
            DraftFlag(
                kind="no_op_filter",
                severity="warn",
                message=(
                    f"Intersection kept {pct:.1f}% of the left step "
                    f"({combined_count:,} of {left_count:,}; right holds "
                    f"{right_count:,})."
                ),
            )
        )
    elif (
        operator == CombineOp.MINUS and left_count > 0 and combined_count == left_count
    ):
        flags.append(
            DraftFlag(
                kind="no_op_filter",
                severity="warn",
                message=(
                    f"Exclusion removed 0 records from the left step "
                    f"({left_count:,} kept; right holds {right_count:,})."
                ),
            )
        )
    elif (
        operator == CombineOp.UNION
        and left_count > 0
        and right_count > 0
        and combined_count == left_count
    ):
        flags.append(
            DraftFlag(
                kind="no_op_filter",
                severity="warn",
                message=(
                    f"Union added 0 new records to the left step "
                    f"({left_count:,} kept; right holds {right_count:,}, already a subset). "
                    "Dropping the redundant branch avoids duplicating the strategy."
                ),
            )
        )
    return flags


def reconciliation_flags(
    *,
    draft_counts: Mapping[str, int],
    wdk_counts: Mapping[str, int | None],
) -> list[DraftFlag]:
    """Flag any step whose committed WDK count is missing or differs from draft."""
    flags: list[DraftFlag] = []
    for step_id, draft_count in draft_counts.items():
        actual = wdk_counts.get(step_id)
        if actual is None:
            flags.append(
                DraftFlag(
                    kind="count_drift",
                    severity="warn",
                    message=(
                        f"Step {step_id} predicted {draft_count:,} in draft, "
                        "but WDK returned no count."
                    ),
                )
            )
        elif actual != draft_count:
            flags.append(
                DraftFlag(
                    kind="count_drift",
                    severity="warn",
                    message=(
                        f"Step {step_id} predicted {draft_count:,} in draft, "
                        f"but WDK holds {actual:,}."
                    ),
                )
            )
    return flags


@dataclass(frozen=True, slots=True)
class DraftEntry:
    """In-memory record of one drafted step, its AST subtree, and member keys."""

    summary: DraftStepSummary
    ast: StrategyStepNode
    record_keys: frozenset[tuple[str, ...]]
    gene_ids: frozenset[str]
    samples_by_id: dict[str, DraftSampleRecord]


@dataclass(slots=True)
class DraftWorkspace:
    """Per-turn in-memory workspace holding drafted steps before commit."""

    entries: dict[str, DraftEntry] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    committed: bool = False
    counter: int = 0

    def next_handle(self) -> str:
        self.counter += 1
        return f"d{self.counter}"

    def add(self, entry: DraftEntry) -> DraftEntry:
        handle = entry.summary.handle
        self.entries[handle] = entry
        if handle not in self.order:
            self.order.append(handle)
        return entry

    def get(self, handle: str) -> DraftEntry | None:
        return self.entries.get(handle)

    def update_anchors(self, handle: str, checked: Mapping[str, bool]) -> DraftEntry:
        entry = self.entries.get(handle)
        if entry is None:
            raise KeyError(handle)
        updated_summary = entry.summary.model_copy(
            update={"checked_anchors": {**entry.summary.checked_anchors, **checked}}
        )
        updated = replace(entry, summary=updated_summary)
        self.entries[handle] = updated
        return updated

    def append_flags(self, handle: str, extra: Sequence[DraftFlag]) -> DraftEntry:
        entry = self.entries.get(handle)
        if entry is None:
            raise KeyError(handle)
        updated_summary = entry.summary.model_copy(
            update={"flags": [*entry.summary.flags, *extra]}
        )
        updated = replace(entry, summary=updated_summary)
        self.entries[handle] = updated
        return updated

    def mark_committed(self) -> None:
        self.committed = True

    def snapshot(self, active_handle: str | None = None) -> DraftSnapshot:
        return DraftSnapshot(
            steps=[self.entries[h].summary for h in self.order if h in self.entries],
            active_handle=active_handle,
            committed=self.committed,
        )

    def materialize_for_commit(
        self, handle: str
    ) -> tuple[StrategyStepNode, dict[str, int]]:
        """Clone reused DAG subtrees into unique WDK step IDs and expected counts."""
        entry = self.entries.get(handle)
        if entry is None:
            raise KeyError(handle)
        reserved = {node.id for node in walk(entry.ast)}
        counts_by_ast_id = {
            item.ast.id: item.summary.total_count
            for item in self.entries.values()
            if item.summary.total_count is not None
        }
        seen: set[str] = set()
        expected: dict[str, int] = {}

        def _visit(node: StrategyStepNode) -> StrategyStepNode:
            original_id = node.id
            node_id = original_id
            if node_id in seen:
                suffix = 2
                while (candidate := f"{original_id}_copy_{suffix}") in seen or (
                    candidate in reserved
                ):
                    suffix += 1
                node_id = candidate
            seen.add(node_id)
            if original_id in counts_by_ast_id:
                expected[node_id] = counts_by_ast_id[original_id]
            primary = (
                _visit(node.primary_input) if node.primary_input is not None else None
            )
            secondary = (
                _visit(node.secondary_input)
                if node.secondary_input is not None
                else None
            )
            if (
                node_id == original_id
                and primary is node.primary_input
                and secondary is node.secondary_input
            ):
                return node
            return node.model_copy(
                deep=True,
                update={
                    "id": node_id,
                    "primary_input": primary,
                    "secondary_input": secondary,
                },
            )

        return _visit(entry.ast), expected


def redundant_commit_reason(
    workspace: DraftWorkspace, handle: str, tree: StrategyStepNode
) -> str | None:
    """Reject a committed tree containing a UNION whose right branch added 0 records."""
    nodes = walk(tree)
    clone_count = sum(1 for node in nodes if "_copy_" in node.id)
    for node in nodes:
        base_id = node.id.split("_copy_", 1)[0]
        entry = workspace.entries.get(base_id)
        if entry is None:
            continue
        summary = entry.summary
        if (
            summary.kind == "combine"
            and summary.operator == CombineOp.UNION
            and summary.added_count == 0
            and (summary.total_count or 0) > 0
        ):
            left_ref = summary.left_handle or handle
            clone_note = (
                f" and forces {clone_count} duplicated subtree step(s)"
                if clone_count > 0
                else ""
            )
            return (
                f"Cannot commit draft '{handle}': UNION step '{summary.handle}' "
                f"({summary.label}) adds 0 new records to '{left_ref}' "
                f"({summary.total_count:,} genes){clone_note}. WDK strategies are "
                f"strict trees, so unioning a subset back into its superset is a "
                f"no-op that duplicates steps. Commit '{left_ref}' directly instead "
                "and describe the stricter subset or follow-up tier in your reply."
            )
    return None


__all__ = [
    "DraftEntry",
    "DraftFlag",
    "DraftFlagKind",
    "DraftSampleRecord",
    "DraftSnapshot",
    "DraftStepSummary",
    "DraftWorkspace",
    "OrganismShare",
    "combine_sanity_flags",
    "leaf_sanity_flags",
    "reconciliation_flags",
    "redundant_commit_reason",
]
