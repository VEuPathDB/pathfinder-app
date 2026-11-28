"""Strategist's pre-turn work: take what the site moved onto the stored graph,
measure the recorded build against WDK, play what was written outside this
thread onto every spec the turn holds, give a strategy that has no spec one
derived from what it already is, and brief the turn on what moved since the
thread last answered.

The user can edit the strategy between turns, in the graph editor or on the
site. WDK owns it, so only WDK can say what it holds now.
"""

from __future__ import annotations

from veupathdb.domain.strategy import StrategyAst, walk

from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.analysis_readings import read_every_unread_analysis
from strategist.ai.lead.answered_strategy import (
    analyses_of,
    live_tree,
    the_changes_written_outside,
    the_strategy_now_answers_to,
)
from strategist.ai.lead.turn_briefing import compose_turn_briefing
from strategist.domain.eda_thread import OpenEdaAnalysis
from strategist.domain.last_change import LastChange
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    structure_criteria,
)
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.strategy.site_set_reads import (
    SiteSetReads,
    searches_holding_values,
)
from strategist.domain.strategy.spec_hydration import (
    Analyses,
    analysis_criteria_stated,
    read_under_their_parents,
    site_set_params_dropped,
    spec_from_ast,
    steps_stated_by,
)
from strategist.domain.strategy.spec_reconciliation import (
    spec_the_strategy_holds,
    spec_without_pending_analyses,
)
from strategist.domain.strategy.staleness import detect_build_staleness
from strategist.domain.strategy.stated_regions import spec_with_the_regions_it_runs
from strategist.services.conversations.thread_activity import (
    ThreadActivity,
    read_thread_activity,
)
from strategist.services.eda.analysis_kinds import read_the_unread_kinds
from strategist.services.eda.binding import open_analysis_in
from strategist.services.strategies.data_marks import read_data_marks
from strategist.services.strategies.genome_group_names import (
    spec_with_its_genomes_named,
)
from strategist.services.strategies.live_counts import (
    counts_the_site_holds,
    the_site_dropped_the_strategy,
)
from strategist.services.strategies.organism_params import organism_parameters
from strategist.services.strategies.record_classes import (
    fill_record_classes,
    search_record_types,
)
from strategist.services.strategies.revision_ops import last_change
from strategist.services.strategies.search_sheets import radio_pairs_of
from strategist.services.strategies.sheet_params import (
    published_parameters_of_searches,
    read_or_refuse,
    sheet_params_for_searches,
    sheets_under_their_parents,
)
from strategist.services.strategies.thread_site_read import (
    read_the_site_into_the_thread,
)

__all__ = [
    "attach_change_at_arrival",
    "attach_open_eda_analysis",
    "attach_turn_briefing",
    "hydrate_spec_from_the_strategy",
    "refresh_live_strategy_state",
    "stated_spec_of",
    "strategist_pre_turn",
]


async def strategist_pre_turn(
    state: PipelineState,
    context: Context,
) -> PipelineState:
    """The state the turn runs on: refreshed against WDK, then briefed."""
    answered = state.domain.answered_graph
    refreshed = await refresh_live_strategy_state(state, context)
    async with context.db_session_factory() as session:
        activity = await read_thread_activity(
            session,
            conversation_id=state.conversation_id,
        )
        change = await last_change(session, conversation_id=state.conversation_id)
    attach_change_at_arrival(refreshed, context, change)
    briefed = attach_turn_briefing(refreshed, context, activity, answered=answered)
    return await attach_open_eda_analysis(
        briefed,
        context,
        changed_after_the_card=activity.analysis is not None
        and activity.analysis.not_read is None,
    )


def attach_change_at_arrival(
    state: PipelineState, context: Context, change: LastChange | None
) -> None:
    """Keep the tree the message found, with its counts, and the thread's last
    change, which made it."""
    session = context.strategy_session
    graph = session.get_graph(None)
    state.turn_markers.record_change_at_arrival(
        None if graph is None else graph.to_strategy_ast(sync_state=session.sync_state),
        change,
    )


def attach_turn_briefing(
    state: PipelineState,
    context: Context,
    activity: ThreadActivity,
    *,
    answered: StrategyAst | None,
) -> PipelineState:
    """Render what moved since the thread last answered onto the state.

    ``answered`` is the tree the thread's spec answered to when the turn
    opened, which the refresh has already brought up to the live one.
    """
    spec = state.domain.operational_spec
    state.domain.turn_briefing = compose_turn_briefing(
        activity.model_copy(update={"site_not_read": state.domain.site_not_read}),
        requirements=state.domain.requirements,
        answered=answered,
        live=live_tree(context.strategy_session.get_graph(None)),
        marks=state.domain.data_marks,
        links={} if spec is None else {c.id: c.answers for c in spec.criteria},
    ).render()
    return state


async def attach_open_eda_analysis(
    state: PipelineState,
    context: Context,
    *,
    changed_after_the_card: bool,
) -> PipelineState:
    """Read the analysis the thread holds open onto the state.

    The binding and its preview outlive the message that made them, so the
    turn reads them rather than what this message did.
    """
    async with context.db_session_factory() as session:
        bound = await open_analysis_in(session, conversation_id=state.conversation_id)
    state.domain.open_eda_analysis = (
        None
        if bound is None
        else OpenEdaAnalysis(
            dataset_id=bound.dataset_id,
            analysis_id=bound.analysis_id,
            subset_previewed=bound.subset_previewed,
            changed_after_the_card=changed_after_the_card,
        )
    )
    return state


async def refresh_live_strategy_state(
    state: PipelineState,
    context: Context,
) -> PipelineState:
    """Return the state the turn runs on, with staleness measured live, what
    was written outside played onto every spec, the spec reconstructed when
    the strategy has one and the checkpoint does not, and what each step of
    the spec and of the tree last answered runs on."""
    working_state = state.model_copy(deep=True)
    # The site's own edits reach the stored graph first, so the replay below
    # plays them onto the spec like any change written outside the thread.
    site = await read_the_site_into_the_thread(
        session=context.strategy_session,
        conversation_id=state.conversation_id,
        db_session_factory=context.db_session_factory,
    )
    live = site.live
    working_state.domain.site_not_read = site.not_read
    if live is None:
        await forget_the_verdict_of_a_dropped_strategy(
            working_state.domain, context.strategy_session
        )
    sync_state = context.strategy_session.sync_state
    live_counts = (
        {}
        if live is None or sync_state is None
        else counts_the_site_holds(live, sync_state)
    )
    working_state.domain.stale_build = detect_build_staleness(
        working_state.domain.last_build_outcome,
        built_counts(context.strategy_session.get_graph(None), sync_state),
        live_counts,
    )
    await _class_every_step(context)
    await _stamp_the_analysis_kinds(context)
    await _name_every_genome_group(working_state.domain, context.site_id)
    _read_every_region_back(working_state.domain, context.strategy_session)
    await _answer_what_was_written_outside(working_state, context)
    await hydrate_spec_from_the_strategy(working_state, context)
    _state_every_analysis(working_state, context.strategy_session.get_graph(None))
    await read_every_unread_analysis(working_state.domain, site_id=context.site_id)
    _record_the_spec_the_turn_started_from(working_state)
    _record_the_strategy_at_arrival(working_state, context)
    answered = state.domain.answered_graph
    working_state.domain.data_marks = await read_data_marks(
        context.site_id,
        [
            None if answered is None else spec_from_ast(answered, goal="", listed={}),
            working_state.domain.operational_spec,
        ],
    )
    domain = working_state.domain
    held = searches_holding_values(
        domain.operational_spec, domain.answered_spec, domain.spec_before_turn
    )
    domain.site_set = SiteSetReads.of(
        await published_parameters_of_searches(
            site_id=context.site_id, search_names=held
        )
    )
    return working_state


async def forget_the_verdict_of_a_dropped_strategy(
    domain: StrategyDomainState, session: StrategySession
) -> None:
    sync_state = session.sync_state
    if domain.site_verdict is None or sync_state is None:
        return
    if await the_site_dropped_the_strategy(sync_state, session.site_id):
        domain.site_verdict = None
        domain.verified_revision = ""


def _record_the_strategy_at_arrival(state: PipelineState, context: Context) -> None:
    """Keep the root and every step's count as the message found them."""
    session = context.strategy_session
    graph = session.get_graph(None)
    state.turn_markers.record_arrival(
        None if graph is None else graph.primary_root_id(),
        {} if session.sync_state is None else session.sync_state.step_counts,
    )


def _read_every_region_back(
    domain: StrategyDomainState, session: StrategySession
) -> None:
    graph = session.get_graph(None)
    if domain.operational_spec is not None:
        domain.operational_spec = spec_with_the_regions_it_runs(
            domain.operational_spec, graph
        )
    if domain.answered_spec is not None:
        domain.answered_spec = spec_with_the_regions_it_runs(
            domain.answered_spec, graph
        )


async def _name_every_genome_group(domain: StrategyDomainState, site_id: str) -> None:
    domain.operational_spec = await spec_with_its_genomes_named(
        domain.operational_spec, site_id=site_id
    )
    domain.answered_spec = await spec_with_its_genomes_named(
        domain.answered_spec, site_id=site_id
    )


async def _class_every_step(context: Context) -> None:
    graph = context.strategy_session.get_graph(None)
    if graph is not None:
        await fill_record_classes(context.site_id, graph.steps)


async def _stamp_the_analysis_kinds(context: Context) -> None:
    """Give each step that carries an analysis document and no kind its kind.

    A strategy stored before kinds existed, or a step the canvas added, has
    none; the catalog says which plugin reads it, and the next write stores it.
    """
    graph = context.strategy_session.get_graph(None)
    if graph is not None:
        await read_the_unread_kinds(site_id=context.site_id, graph=graph)


async def _answer_what_was_written_outside(
    state: PipelineState, context: Context
) -> None:
    """Play every change made outside this thread onto every spec it holds.

    A resumed call and a finished background task both re-enter the turn on
    this path, so it runs whatever opened the turn: a spec that skipped it
    would plan against a strategy the researcher no longer has.
    """
    graph = context.strategy_session.get_graph(None)
    if graph is not None and state.domain.answered_spec is None and graph.steps:
        _initialise_the_answered_facts(state, graph)
    await the_changes_written_outside(
        state, site_id=context.site_id, graph=graph, since=state.domain.answered_graph
    )


def _initialise_the_answered_facts(state: PipelineState, graph: StrategyGraph) -> None:
    """Record what an existing thread's strategy already answers to.

    The answer is the plan, or the spec the last dispatch found when the plan
    runs ahead of the strategy, in both cases without the criteria its
    structure names and the strategy holds no step for. Nothing is replayed
    that turn: what moved before the first record is not attributable to
    anyone.
    """
    domain = state.domain
    plan = domain.operational_spec
    found = domain.spec_before_dispatch
    source = found if found is not None and _runs_ahead(plan, graph) else plan
    the_strategy_now_answers_to(state, _the_built_part_of(source, graph), graph)


def _runs_ahead(spec: OperationalSpec | None, graph: StrategyGraph) -> bool:
    """Whether this plan states more than the strategy has reached.

    A plan that is not ready to build holds an answer the thread is still
    waiting for, and one whose structure names a criterion with no live step
    holds a criterion the strategy has not built. Either way the spec the last
    dispatch found is what the strategy answers to.
    """
    if spec is None or not spec.ready_to_build:
        return True
    return bool(structure_criteria(spec.structure) - set(graph.steps))


def _the_built_part_of(
    spec: OperationalSpec | None, graph: StrategyGraph
) -> OperationalSpec | None:
    if spec is None:
        return None
    return spec_the_strategy_holds(spec, graph.steps)


def _state_every_analysis(state: PipelineState, graph: StrategyGraph | None) -> None:
    """State every exported analysis by its binding, on every spec the turn holds.

    A spec written before a criterion could carry a binding states the step's
    document as values; once stated, the call changes nothing.
    """
    analyses = analyses_of(live_tree(graph))
    domain = state.domain
    domain.operational_spec = _stated(domain.operational_spec, analyses)
    domain.spec_before_turn = _stated(domain.spec_before_turn, analyses)
    domain.spec_before_dispatch = _stated(domain.spec_before_dispatch, analyses)
    answered = _stated(domain.answered_spec, analyses)
    # A drop the statement turns into a waiting criterion has no step to answer.
    domain.answered_spec = (
        None if answered is None else spec_without_pending_analyses(answered)
    )


def _stated(spec: OperationalSpec | None, analyses: Analyses) -> OperationalSpec | None:
    return None if spec is None else analysis_criteria_stated(spec, analyses)


def _record_the_spec_the_turn_started_from(state: PipelineState) -> None:
    """Keep the entry spec an edit's dispositions are checked against.

    A turn that resumes a parked call continues the turn that already
    recorded one, so it keeps that record rather than the spec the suspended
    pass had reached.
    """
    if state.resumes_parked_call:
        return
    entry_spec = state.domain.operational_spec
    state.domain.spec_before_turn = (
        None if entry_spec is None else entry_spec.model_copy(deep=True)
    )


async def hydrate_spec_from_the_strategy(
    state: PipelineState, context: Context
) -> None:
    """Describe the live strategy as a spec when no framed spec describes it.

    The graph editor, a saved-strategy import, a checkpoint flush and a step a
    tool wrote this turn all leave a real strategy behind with nothing that
    says what it asks. The stored step
    also carries WDK's own parameters, and the criterion states only the ones
    the search's sheet shows.
    """
    spec = state.domain.operational_spec
    if spec is not None and spec.criteria:
        return
    graph = context.strategy_session.get_graph(None)
    if graph is None or not graph.steps:
        return
    ast = graph.to_strategy_ast(sync_state=context.strategy_session.sync_state)
    if ast is None:
        return
    stated = await stated_spec_of(ast, site_id=context.site_id, goal=state.user_prompt)
    state.domain.operational_spec = stated
    the_strategy_now_answers_to(state, stated, graph)


async def stated_spec_of(
    ast: StrategyAst, *, site_id: str, goal: str
) -> OperationalSpec:
    """The spec a strategy tree states, with each criterion holding only the
    parameters its step's sheet shows, the organism parameter it marks and the
    radio pairs its search declares."""
    search_names = [
        node.search_name for node in walk(ast.root) if node.infer_kind() != "combine"
    ]
    hydrated = spec_from_ast(
        ast,
        goal=goal,
        listed=await search_record_types(site_id, search_names),
        analyses=analyses_of(ast),
    )
    sheets = read_or_refuse(
        site_id,
        await sheet_params_for_searches(site_id=site_id, search_names=search_names),
    )
    under_parents = read_or_refuse(
        site_id,
        await sheets_under_their_parents(
            site_id=site_id, steps=steps_stated_by(hydrated, ast), sheets=sheets
        ),
    )
    marks = await organism_parameters(site_id, search_names)
    pairs = await radio_pairs_of(site_id, search_names)
    hydrated.criteria = [
        c.model_copy(
            update={
                "organism_param": marks.get(c.search_name),
                "radio_pairs": pairs.get(c.search_name, {}),
            }
        )
        for c in hydrated.criteria
    ]
    return read_under_their_parents(
        site_set_params_dropped(hydrated, sheet_params=sheets), under_parents
    )
