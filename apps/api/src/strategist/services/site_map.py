"""What each site of the deployment's sites file holds, one line per site."""

from __future__ import annotations

from veupathdb.wdk import SiteInfo, get_site_router

from strategist.domain.gene_homes import (
    GROUP_RECORD_CLASS,
    PROTEIN_RECORD_CLASS,
    SiteKind,
)
from strategist.services.gene_sets.homes import site_kind

_ORDER: tuple[SiteKind, ...] = ("genomics", "portal", "orthomcl")


def _line(site: SiteInfo) -> str:
    match site_kind(site.id):
        case "genomics":
            return f"{site.display_name}: genes."
        case "portal":
            return (
                f"{site.display_name}: the genes of every site above; one "
                "strategy there holds organisms of several of them."
            )
        case "orthomcl":
            return (
                f"{site.display_name}: {GROUP_RECORD_CLASS} and "
                f"{PROTEIN_RECORD_CLASS} records only, no genes."
            )


def site_map_lines() -> list[str]:
    sites = get_site_router().list_sites()
    return [
        _line(site) for kind in _ORDER for site in sites if site_kind(site.id) == kind
    ]


__all__ = ["site_map_lines"]
