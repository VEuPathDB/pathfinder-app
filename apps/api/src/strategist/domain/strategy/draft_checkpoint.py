"""Serializable snapshot of DraftWorkspace across parked turn checkpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from veupathdb.domain.strategy import StrategyStepNode

from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftSampleRecord,
    DraftStepSummary,
    DraftWorkspace,
)


class SerializedDraftEntry(BaseModel):
    """Pydantic representation of one DraftEntry held across a parked pause."""

    model_config = ConfigDict(extra="ignore")

    summary: DraftStepSummary
    ast: StrategyStepNode
    record_keys: list[list[str]] = Field(default_factory=list)
    gene_ids: list[str] = Field(default_factory=list)
    samples_by_id: dict[str, DraftSampleRecord] = Field(default_factory=dict)


class SerializedDraftWorkspace(BaseModel):
    """Pydantic representation of DraftWorkspace stored while a turn is parked."""

    model_config = ConfigDict(extra="ignore")

    entries: dict[str, SerializedDraftEntry] = Field(default_factory=dict)
    order: list[str] = Field(default_factory=list)
    committed: bool = False
    counter: int = 0


def serialize_draft_workspace(workspace: DraftWorkspace) -> SerializedDraftWorkspace:
    """Snapshot the in-memory DraftWorkspace into checkpoint-safe Pydantic models."""
    return SerializedDraftWorkspace(
        entries={
            handle: SerializedDraftEntry(
                summary=entry.summary,
                ast=entry.ast,
                record_keys=sorted(list(key) for key in entry.record_keys),
                gene_ids=sorted(entry.gene_ids),
                samples_by_id=dict(entry.samples_by_id),
            )
            for handle, entry in workspace.entries.items()
        },
        order=list(workspace.order),
        committed=workspace.committed,
        counter=workspace.counter,
    )


def restore_draft_workspace(saved: SerializedDraftWorkspace | None) -> DraftWorkspace:
    """Rebuild a DraftWorkspace from a checkpointed snapshot, or return empty."""
    if saved is None:
        return DraftWorkspace()
    return DraftWorkspace(
        entries={
            handle: DraftEntry(
                summary=entry.summary,
                ast=entry.ast,
                record_keys=frozenset(tuple(key) for key in entry.record_keys),
                gene_ids=frozenset(entry.gene_ids),
                samples_by_id=dict(entry.samples_by_id),
            )
            for handle, entry in saved.entries.items()
        },
        order=list(saved.order),
        committed=saved.committed,
        counter=saved.counter,
    )
