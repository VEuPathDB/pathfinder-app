"""The values one set_criterion call binds: the proposal on each parameter's
scale, then each value with who set it and the label the site gives it."""

from __future__ import annotations

from veupathdb.domain.parameters import ParamValue
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import ParameterInfo, ParamFetcher, ortho_taxonomy

from strategist.ai.agents.state import AgentToolState
from strategist.ai.tools.standalone._frame_measure import labelled_picks
from strategist.ai.tools.standalone._frame_proposals import CriterionCall
from strategist.ai.tools.standalone._frame_sources import (
    bound_values,
    card_values_of,
    on_the_sites_scale,
    stated_by_their_taxa,
    with_choices,
)
from strategist.domain.refusal import Problems
from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.named_taxa import (
    OrganismTree,
    organism_trees,
    phyletic_organism_tree,
)
from strategist.domain.strategy.one_sided import with_open_ends_bound
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
    RequirementLink,
)
from strategist.domain.strategy.organism_steps import UNMARKED_ORGANISM_PARAMS
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.strategy.value_choice import choices_judged
from strategist.services.strategies.sheet_params import vocabularies_under


def _with_open_ends(
    call: CriterionCall,
    infos: list[ParameterInfo],
    answers: list[RequirementLink],
    requirements: list[Constraint],
) -> tuple[CriterionCall, list[str]]:
    kinds = {info.name: info.param_kind for info in infos}
    ranges = {n: v for n, v in call.values.items() if kinds.get(n) == "number-range"}
    opened, corrections = with_open_ends_bound(ranges, answers, requirements, infos)
    moved = {n: v for n, v in opened.items() if v != ranges[n]}
    return call.with_values(moved), corrections


def proposed_call(
    call: CriterionCall,
    infos: list[ParameterInfo],
    state: AgentToolState,
    answers: list[RequirementLink],
) -> tuple[CriterionCall, list[str]]:
    """The read call with each number on its parameter's scale and each range's
    open end bound, and one correction for each change."""
    requirements = state.stated_requirements
    rescaled, corrections = on_the_sites_scale(call, infos, answers, requirements)
    opened, ends = _with_open_ends(rescaled, infos, answers, requirements)
    return opened, [*corrections, *ends]


async def _taxa_trees(site_id: str, definition: WDKSearch) -> dict[str, OrganismTree]:
    trees = organism_trees(definition)
    param = UNMARKED_ORGANISM_PARAMS.get(definition.url_segment)
    taxonomy = None if param is None else await ortho_taxonomy(site_id)
    if param is not None and taxonomy is not None:
        trees[param] = phyletic_organism_tree(taxonomy)
    return trees


async def sourced_values(
    state: AgentToolState,
    call: CriterionCall,
    values: dict[str, ParamValue],
    *,
    site_id: str,
    definition: WDKSearch,
    infos: list[ParameterInfo],
    fetch_at: ParamFetcher,
    site_supplied: set[str],
    reason: str,
    answers: list[RequirementLink],
) -> tuple[dict[str, BoundValue], list[Measurement], Problems]:
    """Each value with who set it, and the label the site gives each pick; a
    value equal to a requirement the call links it to is stated. ``infos`` is
    the published sheet, and each dependent vocabulary is read under the bound
    parents."""
    draft = state.operational_spec_draft
    read = await vocabularies_under(fetch_at, infos, values)
    criterion = Criterion(
        id=call.criterion_id,
        text=call.text,
        search_name=call.search_name,
        answers=answers,
        organism_param=next((i.name for i in infos if i.organism_param), None),
        resolved_params=bind_values(values, "default", read),
    )
    requirements = state.stated_requirements
    bound = bound_values(
        criterion,
        infos=read,
        site_supplied=site_supplied,
        requirements=requirements,
        reason=reason,
        card_values=card_values_of(draft, call.criterion_id),
    )
    labels, unlabelled = await labelled_picks(fetch_at, infos, call, bound)
    trees = await _taxa_trees(site_id, definition)
    named = stated_by_their_taxa(bound, trees, requirements)
    chosen = with_choices(
        criterion.model_copy(update={"resolved_params": named}),
        infos=read,
        requirements=requirements,
        offered=state.offered_alternatives,
        reason=reason,
    )
    judged = criterion.model_copy(update={"resolved_params": chosen})
    return choices_judged(draft, judged, requirements), labels, unlabelled


__all__ = ["proposed_call", "sourced_values"]
