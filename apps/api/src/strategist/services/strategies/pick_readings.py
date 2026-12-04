"""The readings of a pick or a filter: the counts at the site's default and at
other options, and the options of the vocabulary a pick did not take."""

from __future__ import annotations

from veupathdb.domain.parameters import (
    ParamValue,
    from_wire,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.value_binding import pick_terms


def site_default(info: ParameterInfo) -> ParamValue | None:
    """The value the site sends when nothing is proposed; None for a pick whose
    default takes no option, which is no reading the search answers."""
    wire = info.default_value or ""
    if info.param_kind == "filter":
        return from_wire("filter", wire)
    default = from_wire(info.param_kind, wire) if wire.strip() else None
    return default if default is not None and pick_terms(default) else None


__all__ = ["site_default"]
