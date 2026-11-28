from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

from veupathdb.domain.parameters import ParamValue
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.tools.standalone._frame_sources import bound_values
from strategist.domain.strategy.constraints import Constraint
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    RequirementLink,
)
from strategist.domain.strategy.value_binding import bind_values


def sourced_on_sheet(
    values: Mapping[str, ParamValue],
    infos: Sequence[ParameterInfo],
    *,
    requirements: Sequence[Constraint] = (),
    links: Sequence[RequirementLink] = (),
    site_supplied: Collection[str] = (),
    card_values: Mapping[str, BoundValue] | None = None,
) -> dict[str, BoundValue]:
    criterion = Criterion(
        id="c_one",
        text="the criterion",
        search_name="S",
        answers=list(links),
        resolved_params=bind_values(dict(values), "default", list(infos)),
    )
    return bound_values(
        criterion,
        infos=list(infos),
        site_supplied=set(site_supplied),
        requirements=requirements,
        reason="the model's reason",
        card_values=card_values or {},
    )
