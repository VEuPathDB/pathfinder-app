"""Who set each value a criterion binds, decided by the tool from data."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from types import MappingProxyType

from veupathdb.domain.parameters import (
    NumberValue,
    ParamKind,
    ParamValue,
    StringValue,
    UnboundParameter,
    decimal_text,
)
from veupathdb.wdk import WDKSearch, WDKStringParam
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.tools.standalone._frame_proposals import CriterionCall
from strategist.ai.tools.standalone._frame_rationale import ChosenWhy, SearchChoice
from strategist.domain.log2_scale import scale_of
from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.expression_handles import stated_text
from strategist.domain.strategy.fold_grounding import rescaled_cut
from strategist.domain.strategy.named_taxa import OrganismTree
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OpenSlot,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.stated_source import StatedSource
from strategist.domain.strategy.step_rationale import SearchRationale
from strategist.domain.strategy.value_binding import pick_terms
from strategist.domain.strategy.value_choice import with_choice
from strategist.domain.strategy.value_source import (
    stated_source,
    stating_requirement,
    value_source,
)
from strategist.services.strategies.parameter_rules import rules_of

_NO_CARD: Mapping[str, BoundValue] = MappingProxyType({})
_TEXT: ParamKind = "string"


def _set_by_site(info: ParameterInfo | None) -> bool:
    return info is not None and rules_of(info).source == "site"


def bound_values(
    criterion: Criterion,
    *,
    infos: list[ParameterInfo],
    site_supplied: set[str],
    requirements: Sequence[Constraint],
    reason: str,
    card_values: Mapping[str, BoundValue] = _NO_CARD,
) -> dict[str, BoundValue]:
    """Each value the criterion binds, read on the published sheet, with who
    set it. A value the site supplied or only the site sets is the default."""
    card_held = {name: held.value for name, held in card_values.items()}
    by_name = {info.name: info for info in infos}
    bound: dict[str, BoundValue] = {}
    for name, held in criterion.resolved_params.items():
        source = (
            "default"
            if _set_by_site(by_name.get(name))
            else value_source(
                held.value,
                placeholder=held.placeholder,
                unset=held.unset or name in site_supplied,
                stated_by=stating_requirement(criterion, name, requirements),
                card_value=card_held.get(name),
            )
        )
        match source:
            case StatedSource():
                bound[name] = held.sourced(source)
            case "chosen":
                bound[name] = held.sourced("chosen", reason)
            case "card":
                bound[name] = held.sourced("card", card_values[name].basis)
            case "default":
                bound[name] = held.sourced("default")
    return bound


def _number(value: ParamValue) -> float | None:
    match value:
        case NumberValue(value=number):
            return number
        case StringValue(value=text):
            try:
                return float(text)
            except ValueError:
                return None
        case _:
            return None


def _on_scale(value: ParamValue, number: float) -> ParamValue:
    match value:
        case NumberValue():
            return NumberValue(value=number)
        case _:
            return StringValue(value=decimal_text(number))


def _linked_to(
    name: str, answers: Sequence[RequirementLink], requirements: Sequence[Constraint]
) -> list[Constraint]:
    linked = {a.requirement for a in answers if a.param in (name, None)}
    return [c for c in requirements if c.id in linked]


def on_the_sites_scale(
    call: CriterionCall,
    infos: list[ParameterInfo],
    answers: Sequence[RequirementLink],
    requirements: Sequence[Constraint],
) -> tuple[CriterionCall, list[str]]:
    """The call with each number that is a linked requirement's fold cut on the
    other scale than its parameter's display name converted to that
    parameter's scale, and one correction for each."""
    shown = {info.name: info.display_name for info in infos}
    converted: dict[str, ParamValue] = {}
    corrections: list[str] = []
    for name, value in call.values.items():
        number = _number(value)
        site = scale_of(shown.get(name, ""))
        found = (
            None
            if number is None
            else rescaled_cut(number, site, _linked_to(name, answers, requirements))
        )
        if found is None:
            continue
        held = found.requirement
        converted[name] = _on_scale(value, found.cut)
        corrections.append(
            f"{name} ({shown[name]}) takes a {site} value, so "
            f"{held.quote or held.requested_value!r} binds as "
            f"{stated_text(name, converted[name])}"
        )
    return call.with_values(converted), corrections


def stated_by_their_taxa(
    bound: dict[str, BoundValue],
    trees: Mapping[str, OrganismTree],
    requirements: Sequence[Constraint],
) -> dict[str, BoundValue]:
    """The values with each organism pick whose taxon a requirement states
    recorded as stated, with that taxon and the requirement's words. ``trees``
    holds the organism tree of each organism parameter."""
    restated = dict(bound)
    for name, held in bound.items():
        tree = trees.get(name)
        if held.source == "stated" or tree is None:
            continue
        named = tree.named(pick_terms(held.value), requirements)
        if named is not None:
            taxon, words = named
            restated[name] = held.sourced(stated_source(words, taxon))
    return restated


def with_choices(
    criterion: Criterion,
    *,
    infos: list[ParameterInfo],
    requirements: Sequence[Constraint],
    offered: Sequence[str],
    reason: str,
) -> dict[str, BoundValue]:
    by_name = {info.name: info for info in infos}
    return {
        name: held
        if _set_by_site(by_name.get(name))
        else with_choice(
            held,
            stating_requirement(criterion, name, requirements),
            requirements,
            offered,
            reason,
        )
        for name, held in criterion.resolved_params.items()
    }


def chosen_reason(why: SearchChoice | None, chosen: ChosenWhy) -> str:
    """The model's reason for the binding, or the reason the criterion held."""
    if why is not None:
        return why.reason
    match chosen.rationale:
        case SearchRationale(reason=reason):
            return reason
        case _:
            return ""


def card_values_of(spec: OperationalSpec, criterion_id: str) -> dict[str, BoundValue]:
    """The values an answered card bound on the criterion the draft holds."""
    return next((c.set_by("card") for c in spec.criteria if c.id == criterion_id), {})


def pasted_params(definition: WDKSearch) -> frozenset[str]:
    pasted: set[str] = set()
    for param in definition.parameters or []:
        match param:
            case WDKStringParam(is_multi_line=True):
                pasted.add(param.name)
            case _:
                continue
    return frozenset(pasted)


def open_slots(
    criterion_id: str,
    slots: Sequence[UnboundParameter],
    infos: list[ParameterInfo],
    pasted: Collection[str],
) -> list[OpenSlot]:
    """Each parameter the binding left open, with the kind its sheet gives it.

    A parameter the sheet does not list takes text, as the site takes any value.
    """
    kinds: dict[str, ParamKind] = {info.name: info.param_kind for info in infos}
    return [
        OpenSlot(
            criterion_id=criterion_id,
            param_name=slot.param_name,
            param_kind=kinds.get(slot.param_name, _TEXT),
            pasted=slot.param_name in pasted,
            question=slot.question,
            options=slot.options,
        )
        for slot in slots
    ]
