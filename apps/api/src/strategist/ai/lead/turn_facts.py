"""The facts part of a turn, read from the strategy the site holds."""

from __future__ import annotations

from collections.abc import Mapping

from veupathdb.domain.strategy import StrategyStep
from veupathdb_mcp.catalog import SUBSET_QUERY

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.facts_reads import (
    listed_ids,
    read_sources,
    saved_sets,
    with_counts_before,
)
from strategist.ai.lead.last_change import the_last_change
from strategist.ai.lead.tally_steps import tallies_with_paths
from strategist.ai.lead.unsaved_set import result_not_saved
from strategist.ai.tools.standalone.graph_helpers import counted_noun
from strategist.domain.control_result_facts import control_result_fact
from strategist.domain.gene_homes import gene_record_class
from strategist.domain.read_facts import read_fact
from strategist.domain.removal_facts import CountedInput, removals
from strategist.domain.strategy.build_outcome import built_counts
from strategist.domain.strategy.combine_sides import Side
from strategist.domain.strategy.record_class_check import step_class_of
from strategist.domain.strategy.session import StrategyGraph
from strategist.domain.strategy.types import SyncStateProtocol
from strategist.domain.too_few_controls import too_few_controls_fact
from strategist.domain.turn_facts import (
    UNCHECKED_PROSE,
    StepFact,
    StrategyLinkFact,
    TurnFacts,
)
from strategist.domain.unrevisable_subset import unrevisable_subset_caveats
from strategist.domain.zero_combine import zero_combine_caveats
from strategist.services.gene_sets.homes import site_kind
from strategist.services.strategies.result_list import live_result_list_url


def _strategy_link(
    site_id: str, sync: SyncStateProtocol | None
) -> StrategyLinkFact | None:
    url = live_result_list_url(site_id, sync)
    return None if url is None else StrategyLinkFact(site_id=site_id, url=url)


def _step_fact(
    step: StrategyStep,
    counts: Mapping[str, int | None],
    errors: Mapping[str, str],
    noun: str,
) -> StepFact:
    return StepFact(
        step_id=step.id,
        display_name=step.display_name or step.display_label,
        operator=None if step.operator is None else step.operator.value,
        count=counts.get(step.id),
        error=errors.get(step.id, ""),
        record_noun=noun,
    )


def _built_steps(
    graph: StrategyGraph | None, sync: SyncStateProtocol | None
) -> list[StepFact]:
    """The steps under the strategy's root, each after the inputs it reads."""
    root_id = None if graph is None else graph.primary_root_id()
    if graph is None or root_id is None:
        return []
    counts = built_counts(None, sync).by_step
    errors = {} if sync is None else dict(sync.wdk_push_errors)
    record_types = _record_types(graph)
    ordered = graph.steps_in_tree_order(root_id)
    facts = {
        step.id: _step_fact(step, counts, errors, counted_noun(record_types[step.id]))
        for step in ordered
    }
    return [
        facts[step.id].model_copy(
            update={
                "removals": removals(
                    step.operator,
                    facts[step.id].count,
                    {
                        Side.LEFT: _counted_input(step.primary_input_id, facts),
                        Side.RIGHT: _counted_input(step.secondary_input_id, facts),
                    },
                )
            }
        )
        for step in ordered
    ]


def _counted_input(
    step_id: str | None, facts: Mapping[str, StepFact]
) -> CountedInput | None:
    read = facts.get(step_id or "")
    return None if read is None else CountedInput(read.display_name, read.count)


def _record_types(graph: StrategyGraph | None) -> dict[str, str | None]:
    if graph is None:
        return {}
    return {step_id: step_class_of(graph.steps, step_id) for step_id in graph.steps}


def turn_facts(
    deps: LeadDeps, *, refusal: str = "", settled: bool = False
) -> TurnFacts:
    """Everything this turn shows beside its reply.

    ``refusal`` is the provider's or the site's refusal that ended the turn,
    whole.
    """
    state = deps.state
    markers = state.turn_markers
    domain = state.domain
    session = deps.runtime.strategy_session
    graph = session.get_graph(None)
    built = with_counts_before(_built_steps(graph, session.sync_state), markers)
    genes = gene_record_class(site_kind(deps.runtime.site_id))
    noun = counted_noun(graph.record_type if graph and graph.steps else genes)
    sources = read_sources(markers, built, session.sync_state)
    return TurnFacts(
        record_noun=noun,
        steps=built,
        root_count=built[-1].count if built else None,
        root_count_before=markers.root_count_before() if built else None,
        last_change=the_last_change(deps),
        strategy_link=_strategy_link(deps.runtime.site_id, session.sync_state)
        if built
        else None,
        shows_strategy=bool(built) and settled and not markers.changed_strategy,
        caveats=[
            *(
                []
                if graph is None or session.sync_state is None
                else zero_combine_caveats(
                    graph.steps, session.sync_state.step_counts, noun
                )
            ),
            *(
                []
                if graph is None
                else unrevisable_subset_caveats(graph.steps, SUBSET_QUERY)
            ),
        ],
        saved=saved_sets(markers, genes),
        unsaved=result_not_saved(deps.runtime.site_id, graph, session.sync_state)
        if markers.changed_strategy
        else None,
        control_results=[
            control_result_fact(run.evidence) for run in markers.control_tests
        ],
        sources=sources,
        listed=listed_ids(
            deps.runtime.site_id,
            markers,
            built,
            session.sync_state,
            sources,
            _record_types(graph),
        ),
        shown_before=list(domain.shown_records),
        comparisons=list(markers.comparisons),
        memberships=list(markers.memberships),
        statistics=list(domain.statistics),
        reads=[
            read_fact(fact)
            for fact in (held.fact() for held in domain.computed_comparisons.values())
        ]
        + (
            []
            if markers.too_few_controls is None
            else [too_few_controls_fact(markers.too_few_controls)]
        )
        + markers.table_reads,
        tallies=tallies_with_paths(session, markers.tallies),
        result_step_id=None
        if not built or session.sync_state is None
        else session.sync_state.wdk_root_step_id,
        refusal=refusal,
        unchecked=UNCHECKED_PROSE if markers.unchecked_reply else "",
    )


__all__ = ["turn_facts"]
