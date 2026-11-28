"""The two facts that join the plan and the strategy, and how they are kept.

``answered_spec`` is the last spec the strategy was made to answer to, and
``answered_graph`` is the tree it held at that moment. Everything between that
tree and the tree the strategy holds now was written outside this thread, and
it is played onto the specs the turn holds.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import NamedTuple

from veupathdb.domain.strategy import StrategyAst, StrategyStepNode, settings_of

from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.ast_diff import nodes_of
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.outside_changes import OutsideChanges, outside_changes
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.spec_hydration import (
    Analyses,
    Sheets,
    StepReading,
    StepSheets,
    read_under_their_parents,
)
from strategist.domain.strategy.spec_reconciliation import (
    spec_without_pending_analyses,
)
from strategist.domain.strategy.spec_replay import (
    spec_replaying,
    steps_the_replay_reads,
)
from strategist.domain.strategy.step_words import StepWords
from strategist.services.eda.export import exported_analysis
from strategist.services.strategies.organism_params import organism_parameters
from strategist.services.strategies.record_classes import search_record_types
from strategist.services.strategies.search_sheets import radio_pairs_of
from strategist.services.strategies.sheet_params import (
    read_or_refuse,
    sheet_params_for_searches,
    sheets_under_their_parents,
)
from strategist.services.strategies.sync_state import SiteFold, ensure_sync_state

__all__ = [
    "analyses_of",
    "live_tree",
    "take_the_sites_fold",
    "the_changes_written_outside",
    "the_strategy_now_answers_to",
    "the_thread_wrote_the_strategy",
]


def live_tree(graph: StrategyGraph | None) -> StrategyAst | None:
    """The tree the strategy holds now, with no WDK reading on it."""
    return None if graph is None else graph.to_strategy_ast()


def analyses_of(live: StrategyAst | None) -> dict[str, AnalysisBinding]:
    """The live steps that export an analysis, by step id, read as bindings.

    Each step is read as the kind the stored strategy records for it.
    """
    if live is None:
        return {}
    words = StepWords.of(live)
    return {
        step_id: binding
        for step_id, node in nodes_of(live).items()
        if (
            binding := exported_analysis(
                words.kind_of(step_id, node.search_name), node.parameters
            )
        )
        is not None
    }


def the_strategy_now_answers_to(
    state: PipelineState,
    spec: OperationalSpec | None,
    graph: StrategyGraph | None,
) -> None:
    """Record the spec the strategy now answers to, and the tree it holds.

    Every path that makes the strategy state what the spec says calls this: a
    build, a pushed edit, a delete, a clear, an export and a hydration. A
    criterion waiting for its analysis has no step, so no strategy answers it.
    """
    domain = state.domain
    domain.answered_spec = (
        None
        if spec is None
        else spec_without_pending_analyses(spec).model_copy(deep=True)
    )
    domain.answered_graph = live_tree(graph)


async def the_changes_written_outside(
    state: PipelineState,
    *,
    site_id: str,
    graph: StrategyGraph | None,
    since: StrategyAst | None,
) -> OutsideChanges:
    """Play what was written outside this thread onto every spec the turn holds.

    The turn's own baselines move with it, so the ledger reports this turn's
    work and not the researcher's own edit.
    """
    domain = state.domain
    live = live_tree(graph)
    changes = outside_changes(since, live)
    reading = await _the_replay_reading(site_id, domain, changes, live)
    # A step the answer states and the plan does not is a drop the plan
    # carries, so the plan keeps it out.
    dropped = _the_plan_leaves_out(domain)
    # A baseline is the record of a moment, so it takes what was written
    # outside it and nothing else: a step this turn added is never absorbed
    # into the record the turn is measured against.
    a_moment = dropped | _every_step_but_the_ones_added_outside(changes, live)
    domain.operational_spec = domain.follow_readings(
        domain.operational_spec,
        _replayed(
            domain.operational_spec, changes, live, reading, may_leave_out=dropped
        ),
    )
    domain.spec_before_turn = _replayed(
        domain.spec_before_turn, changes, live, reading, may_leave_out=a_moment
    )
    domain.spec_before_dispatch = _replayed(
        domain.spec_before_dispatch, changes, live, reading, may_leave_out=a_moment
    )
    domain.answered_spec = _replayed(domain.answered_spec, changes, live, reading)
    domain.answered_graph = live
    return changes


async def take_the_sites_fold(
    state: PipelineState, session: StrategySession, *, site_id: str
) -> OutsideChanges:
    """Play onto every spec the values the turn's commits took onto the graph from
    the site, as a change written outside the thread. A value the turn moved
    since is the turn's own and is not played."""
    sync_state = ensure_sync_state(session)
    graph = session.get_graph(None)
    live = live_tree(graph)
    if not sync_state.site_fold or live is None:
        return OutsideChanges()
    since = _as_it_stood(live, sync_state.site_fold)
    return await the_changes_written_outside(
        state, site_id=site_id, graph=graph, since=since
    )


def _as_it_stood(ast: StrategyAst, fold: Mapping[str, SiteFold]) -> StrategyAst:
    def node(at: StrategyStepNode) -> StrategyStepNode:
        taken = fold.get(at.id)
        update: dict[str, object] = {
            "primary_input": None
            if at.primary_input is None
            else node(at.primary_input),
            "secondary_input": None
            if at.secondary_input is None
            else node(at.secondary_input),
        }
        if taken is not None:
            update.update(_what_the_fold_replaced(at, taken))
        return at.model_copy(update=update)

    return ast.model_copy(
        update={
            "root": node(ast.root),
            "detached_roots": [node(r) for r in ast.detached_roots],
        }
    )


def _what_the_fold_replaced(at: StrategyStepNode, taken: SiteFold) -> dict[str, object]:
    now = settings_of(at)
    before = dict(taken.before)
    update: dict[str, object] = {
        name: before[name]
        for name in taken.before.changed(taken.after)
        if name != "parameters" and name not in now.changed(taken.after)
    }
    params = {
        name: taken.before.parameters[name]
        for name, value in now.parameters.items()
        if name in taken.after.parameters
        and name in taken.before.parameters
        and value == taken.after.parameters[name]
        and value != taken.before.parameters[name]
    }
    if params:
        update["parameters"] = {**now.parameters, **params}
    return update


def _the_plan_leaves_out(domain: StrategyDomainState) -> frozenset[str]:
    """The criteria the answered spec states and the plan does not."""
    answered = domain.answered_spec
    plan = domain.operational_spec
    if answered is None or plan is None:
        return frozenset()
    return frozenset({c.id for c in answered.criteria} - {c.id for c in plan.criteria})


def _every_step_but_the_ones_added_outside(
    changes: OutsideChanges, live: StrategyAst | None
) -> frozenset[str]:
    """The live steps a record of a moment is not asked to state."""
    if live is None:
        return frozenset()
    added = {step.step_id for step in changes.added}
    return frozenset(step_id for step_id in nodes_of(live) if step_id not in added)


async def the_thread_wrote_the_strategy(
    state: PipelineState,
    *,
    site_id: str,
    graph: StrategyGraph | None,
    before: StrategyAst | None,
) -> None:
    """Take onto the spec what a pass of this thread wrote on the steps.

    The plan and the answer state what the strategy now holds, so the next
    edit does not undo it. The turn's own baselines stay where they are: this
    turn made the change, and the ledger reports it.
    """
    domain = state.domain
    live = live_tree(graph)
    changes = outside_changes(before, live)
    reading = await _the_replay_reading(site_id, domain, changes, live)
    dropped = _the_plan_leaves_out(domain)
    domain.operational_spec = domain.follow_readings(
        domain.operational_spec,
        _replayed(
            domain.operational_spec, changes, live, reading, may_leave_out=dropped
        ),
    )
    domain.answered_spec = _replayed(domain.answered_spec, changes, live, reading)
    domain.answered_graph = live


class _Reading(NamedTuple):
    """How the replay reads the live steps: their sheets, the sheets their own
    parents answer, their analyses, and the organism parameter and the radio pairs
    each search it read declares."""

    sheets: Sheets
    under_parents: StepSheets
    analyses: Analyses
    searches: frozenset[str]
    marks: Mapping[str, str]
    pairs: Mapping[str, dict[str, str]]
    classes: Mapping[str, str]


async def _the_replay_reading(
    site_id: str,
    domain: StrategyDomainState,
    changes: OutsideChanges,
    live: StrategyAst | None,
) -> _Reading:
    stated = {c.id for spec in _every_spec(domain) for c in spec.criteria}
    steps = steps_the_replay_reads(changes, live, stated)
    searches = frozenset(step.node.search_name for step in steps)
    named = {c.search_name for spec in _every_spec(domain) for c in spec.criteria}
    held = {node.search_name for node in nodes_of(live).values()} if live else set()
    classes = await search_record_types(site_id, (named | held) - {""})
    if not searches:
        return _Reading({}, {}, analyses_of(live), searches, {}, {}, classes)
    sheets = read_or_refuse(
        site_id,
        await sheet_params_for_searches(site_id=site_id, search_names=sorted(searches)),
    )
    return _Reading(
        sheets=sheets,
        under_parents=read_or_refuse(
            site_id,
            await sheets_under_their_parents(
                site_id=site_id, steps=steps, sheets=sheets
            ),
        ),
        analyses=analyses_of(live),
        searches=searches,
        marks=await organism_parameters(site_id, searches),
        pairs=await radio_pairs_of(site_id, searches),
        classes=classes,
    )


def _replayed(
    spec: OperationalSpec | None,
    changes: OutsideChanges,
    live: StrategyAst | None,
    reading: _Reading,
    *,
    may_leave_out: Collection[str] = (),
) -> OperationalSpec | None:
    if spec is None:
        return None
    replayed = spec_replaying(
        spec,
        changes,
        live,
        StepReading(reading.sheets, reading.classes, reading.analyses),
        may_leave_out=may_leave_out,
    )
    replayed = read_under_their_parents(replayed, reading.under_parents)
    if not reading.searches:
        return replayed
    marked = [
        c.model_copy(
            update={
                "organism_param": reading.marks.get(c.search_name),
                "radio_pairs": reading.pairs.get(c.search_name, {}),
            }
        )
        if c.search_name in reading.searches
        else c
        for c in replayed.criteria
    ]
    return replayed.model_copy(update={"criteria": marked})


def _every_spec(domain: StrategyDomainState) -> list[OperationalSpec]:
    """Every spec this turn reads, plans against or restores to."""
    held = (
        domain.operational_spec,
        domain.answered_spec,
        domain.spec_before_turn,
        domain.spec_before_dispatch,
    )
    return [spec for spec in held if spec is not None]
