"""In-memory working state for a strategy that is under construction during a
chat session."""

from collections.abc import Iterable, Mapping

from pydantic import ConfigDict
from veupathdb import get_logger
from veupathdb.domain.strategy import (
    StepKind,
    StepValidation,
    StrategyAst,
    StrategyStep,
    parent_of,
    rebuild_tree,
    root_ids,
    subtree_ids,
)
from veupathdb.model import CamelModel

from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.domain.strategy.step_words import StampedKind, StepWords
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.domain.unread import Unread

logger = get_logger(__name__)


def not_a_step(named: object, held: Iterable[object]) -> str:
    listed = ", ".join(str(step) for step in held) or "no step yet"
    return f"Step {named} is not a step of this strategy. It holds {listed}."


class NoResultStep(CamelModel):
    model_config = ConfigDict(frozen=True)

    title: str
    detail: str


class StrategyHistoryEntry(CamelModel):
    """One undo history entry. The history is transient and rebuilds on load."""

    description: str
    strategy_ast: StrategyAst


class StrategyGraph:
    """State for a single strategy graph."""

    def __init__(self, graph_id: str, name: str, site_id: str) -> None:
        self.id = graph_id
        self.name = name
        self.site_id = site_id
        # The record type is set on the first step or on import of a strategy.
        self.record_type: str | None = None
        self.description: str | None = None
        self.steps: dict[str, StrategyStep] = {}
        # A root is a step that no other step consumes. A complete strategy has
        # exactly one root.
        self.roots: set[str] = set()
        self.history: list[StrategyHistoryEntry] = []
        self.last_step_id: str | None = None
        # The researcher's words, the search choice, the analysis kind and the
        # name Strategist gave each step, keyed by step id.
        self.words = StepWords()
        # The searches whose catalog read failed. Each turn builds its own graph,
        # so this holds for one turn, and it is never stored.
        self.unreadable_searches: set[str] = set()

    def note_words(self, newer: StepWords) -> None:
        """Take the words for the steps the graph holds, and forget the rest.

        A step that carries the name Strategist gave it takes the newer name,
        less the label of any value the step no longer holds.
        """
        titles = {
            step_id: title.kept(self.steps[step_id].parameters)
            for step_id, title in newer.titles.items()
            if step_id in self.steps
        }
        for step_id, title in titles.items():
            step = self.steps[step_id]
            if self.words.generated(step_id, step.display_name):
                step.display_name = title.name
        self.words = self.words.noted(
            newer.model_copy(update={"titles": titles}), self.steps
        )

    def analysis_kind_of(self, step_id: str) -> AnalysisKind | None:
        """The step's kind, when it was read for the search the step runs now."""
        step = self.steps.get(step_id)
        if step is None:
            return None
        return self.words.kind_of(step_id, step.search_name)

    def note_analysis_kinds(self, kinds: Mapping[str, StampedKind]) -> None:
        """Take the kinds for the steps the graph holds, and forget the rest."""
        self.note_words(StepWords(analysis_kinds=dict(kinds)))

    def site_step_count(self) -> int:
        """The steps the site counts: every search and transform, no combine."""
        return sum(
            1 for step in self.steps.values() if step.kind is not StepKind.COMBINE
        )

    def primary_root_id(self) -> str | None:
        """Return the root of the main strategy tree.

        The largest subtree wins. A tie goes to the step that was added first,
        so the result is stable across calls.
        """
        if not self.roots:
            return None
        if len(self.roots) == 1:
            return next(iter(self.roots))
        ordered = [sid for sid in self.steps if sid in self.roots]
        return max(
            ordered,
            key=lambda sid: (self.subtree_size(sid), -ordered.index(sid)),
        )

    def steps_in_tree_order(self, root_id: str) -> list[StrategyStep]:
        """The steps under the root, each after the inputs it reads."""
        step = self.steps[root_id]
        inputs = [s for sid in step.input_ids() for s in self.steps_in_tree_order(sid)]
        return [*inputs, step]

    def subtree_size(self, step_id: str) -> int:
        return len(subtree_ids(step_id, self.steps))

    def to_strategy_ast(
        self,
        root_step_id: str | None = None,
        sync_state: SyncStateProtocol | None = None,
        *,
        include_detached: bool = True,
    ) -> StrategyAst | None:
        """Produce a typed plan payload for API responses and persistence.

        With ``include_detached=False`` the payload holds only the subtree
        under the root, which is the shape WDK accepts.
        """
        root_id = root_step_id or self.primary_root_id()
        if root_id is None or root_id not in self.steps:
            return None
        root = rebuild_tree(root_id, self.steps)
        detached = (
            [
                rebuild_tree(sid, self.steps)
                for sid in self.steps
                if sid in self.roots and sid != root_id
            ]
            if include_detached
            else []
        )

        step_counts: dict[str, int] | None = None
        wdk_step_ids: dict[str, int] | None = None
        step_validations: dict[str, StepValidation] | None = None
        wdk_push_errors: dict[str, str] | None = None
        if sync_state is not None:
            if sync_state.step_counts:
                step_counts = {
                    k: v for k, v in sync_state.step_counts.items() if v is not None
                }
            if sync_state.wdk_step_ids:
                wdk_step_ids = dict(sync_state.wdk_step_ids)
            if sync_state.step_validations:
                step_validations = dict(sync_state.step_validations)
            if sync_state.wdk_push_errors:
                wdk_push_errors = dict(sync_state.wdk_push_errors)

        words = self.words.noted(StepWords(), self.steps)
        return StrategyAst(
            record_type=self.record_type or "",
            root=root,
            detached_roots=detached,
            name=self.name,
            description=self.description or None,
            metadata=(
                None if words.empty else words.model_dump(by_alias=True, mode="json")
            ),
            step_counts=step_counts,
            wdk_step_ids=wdk_step_ids,
            step_validations=step_validations,
            wdk_push_errors=wdk_push_errors,
        )

    def parent_of(self, step_id: str) -> tuple[StrategyStep, str] | None:
        """Return the parent of a step and the input slot it occupies, or
        ``None`` when the step is a root or is absent."""
        return parent_of(step_id, self.steps)

    def get_step(self, step_id: str) -> StrategyStep | None:
        return self.steps.get(step_id)

    def recompute_roots(self) -> None:
        """Recompute the root set from the current steps. Call this after a
        bulk mutation such as a delete or a hydration."""
        self.roots = root_ids(self.steps)

    def save_history(self, description: str) -> None:
        """Save current state to history."""
        ast = self.to_strategy_ast()
        if ast is not None:
            self.history.append(
                StrategyHistoryEntry(description=description, strategy_ast=ast),
            )


def strategy_root_id(
    graph: StrategyGraph, sync_state: SyncStateProtocol | None
) -> str | None:
    """The step whose count the strategy is cited with.

    A split graph is cited with the root the last push made the WDK
    strategy's root step. Nothing when the graph is split and no push names
    one. Structural root identity stays with ``primary_root_id``.
    """
    if len(graph.roots) == 1:
        return next(iter(graph.roots))
    if sync_state is None:
        return None
    wdk_root = sync_state.wdk_root_step_id
    if wdk_root is None:
        return None
    return next(
        (sid for sid in graph.roots if sync_state.wdk_step_ids.get(sid) == wdk_root),
        None,
    )


class StrategySession:
    """Session context for the active strategy (graph + chat)."""

    def __init__(self, site_id: str) -> None:
        self.site_id = site_id
        self.graph: StrategyGraph | None = None
        self.sync_state: SyncStateProtocol | None = None
        self.unreadable: Unread | None = None

    def add_graph(self, graph: StrategyGraph) -> None:
        """Register a graph in the session. A session holds one graph, so a
        second, different graph is ignored."""
        if self.graph and self.graph.id != graph.id:
            logger.warning(
                "Ignoring add_graph: session already has an active graph",
                active_graph_id=self.graph.id,
                rejected_graph_id=graph.id,
            )
            return
        self.graph = graph

    def wdk_step_ids(self) -> list[int]:
        """The WDK ids of the steps this session pushed, each once, in order.

        A step gets its id when it is pushed, so a step held only here has none.
        """
        if self.sync_state is None:
            return []
        return sorted(set(self.sync_state.wdk_step_ids.values()))

    def held_wdk_step(self, wdk_step_id: int) -> StrategyStep | None:
        if self.graph is None or self.sync_state is None:
            return None
        steps = self.graph.steps
        return next(
            (
                steps[step_id]
                for step_id, pushed in self.sync_state.wdk_step_ids.items()
                if pushed == wdk_step_id and step_id in steps
            ),
            None,
        )

    def result_step(self, wdk_step_id: int | None) -> int | NoResultStep:
        named = wdk_step_id
        if named is None and self.sync_state is not None:
            named = self.sync_state.wdk_root_step_id
        if named is None:
            return NoResultStep(
                title="conversation has no built result",
                detail=(
                    "The strategy of this conversation has no step on the site "
                    "yet, so it has no result to read or export."
                ),
            )
        if self.held_wdk_step(named) is None:
            return NoResultStep(
                title="step is not in this conversation",
                detail=not_a_step(named, self.wdk_step_ids()),
            )
        return named

    def step_ids(self) -> frozenset[str]:
        return frozenset() if self.graph is None else frozenset(self.graph.steps)

    def get_graph(self, graph_id: str | None) -> StrategyGraph | None:
        """Return the graph with this id, or the active graph when the id is
        ``None``."""
        if not self.graph:
            return None
        if graph_id is None or graph_id == self.graph.id:
            return self.graph
        return None
