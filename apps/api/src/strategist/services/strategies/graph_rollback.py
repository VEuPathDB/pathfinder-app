"""What a batch writes on a graph beside its steps, and how a refused batch puts
the graph back."""

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field
from veupathdb.domain.strategy import StrategyAst, flatten_tree

from strategist.domain.strategy.operations import ReplaceStrategyOp
from strategist.domain.strategy.operations.apply import apply_operation
from strategist.domain.strategy.session import StrategyGraph, StrategyHistoryEntry
from strategist.domain.strategy.step_words import StepWords
from strategist.services.strategies.sync_state import WDKSyncState


class SyncSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    step_counts: dict[str, int | None] = Field(default_factory=dict)
    wdk_step_ids: dict[str, int] = Field(default_factory=dict)
    replaced_wdk_step_ids: tuple[int, ...] = ()
    wdk_push_errors: dict[str, str] = Field(default_factory=dict)


class GraphLabels(BaseModel):
    """What a batch writes on the graph itself, beside its steps."""

    model_config = ConfigDict(frozen=True)

    name: str
    description: str | None = None
    last_step_id: str | None = None
    record_type: str | None = None
    words: StepWords = Field(default_factory=StepWords)
    history: tuple[StrategyHistoryEntry, ...] = ()
    unreadable_searches: frozenset[str] = Field(default_factory=frozenset)
    sync: SyncSnapshot | None = None


def graph_labels(
    graph: StrategyGraph,
    sync_state: WDKSyncState | None = None,
) -> GraphLabels:
    """The name, description, write cursor, words, metadata and optional sync state."""
    sync = (
        None
        if sync_state is None
        else SyncSnapshot(
            step_counts=dict(sync_state.step_counts),
            wdk_step_ids=dict(sync_state.wdk_step_ids),
            replaced_wdk_step_ids=tuple(sync_state.replaced_wdk_step_ids),
            wdk_push_errors=dict(sync_state.wdk_push_errors),
        )
    )
    return GraphLabels(
        name=graph.name,
        description=graph.description,
        last_step_id=graph.last_step_id,
        record_type=graph.record_type,
        words=graph.words,
        history=tuple(graph.history),
        unreadable_searches=frozenset(graph.unreadable_searches),
        sync=sync,
    )


def restore_graph(
    graph: StrategyGraph,
    old_ast: StrategyAst | None,
    entry: GraphLabels,
    sync_state: WDKSyncState | None = None,
) -> None:
    """Put the graph (and optional sync state) back as it was before a failed batch.

    ``apply_operation`` edits the live nodes, so a batch that fails partway
    has already changed the graph. Replaying the pre-batch tree and the labels
    it carried is what makes a rejected batch a no-op rather than a
    half-applied edit. A graph with no tree to replay takes its labels back
    the same way.
    """
    graph.steps.clear()
    graph.roots.clear()
    if old_ast is not None:
        apply_operation(graph, ReplaceStrategyOp(root=old_ast.root))
        for detached in old_ast.detached_roots:
            graph.steps.update(flatten_tree(detached))
        graph.recompute_roots()
    graph.name = entry.name
    graph.description = entry.description
    graph.last_step_id = entry.last_step_id
    graph.record_type = entry.record_type
    graph.words = entry.words
    graph.history = list(entry.history)
    graph.unreadable_searches = set(entry.unreadable_searches)
    if sync_state is not None and entry.sync is not None:
        sync_state.step_counts = dict(entry.sync.step_counts)
        sync_state.wdk_step_ids = dict(entry.sync.wdk_step_ids)
        sync_state.replaced_wdk_step_ids = list(entry.sync.replaced_wdk_step_ids)
        sync_state.wdk_push_errors = dict(entry.sync.wdk_push_errors)


@dataclass(frozen=True)
class RollbackPoint:
    """Deep-copied AST snapshot and graph labels captured before a mutation."""

    old_ast: StrategyAst | None
    labels: GraphLabels

    def restore(
        self, graph: StrategyGraph, sync_state: WDKSyncState | None = None
    ) -> None:
        restore_graph(graph, self.old_ast, self.labels, sync_state)


def capture_rollback(
    graph: StrategyGraph,
    sync_state: WDKSyncState | None = None,
) -> RollbackPoint:
    """Capture the pre-mutation tree and metadata so failed edits roll back cleanly."""
    snapshot = graph.to_strategy_ast(sync_state=sync_state)
    # Deep-copy because apply_operation mutates live nodes in place.
    old_ast = snapshot.model_copy(deep=True) if snapshot is not None else None
    return RollbackPoint(old_ast=old_ast, labels=graph_labels(graph, sync_state))
