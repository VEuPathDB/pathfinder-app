"""How the mock's FRAME binds a canned spec, and the result it answers with.

Each criterion reads its parameter sheet (``set_criterion`` with no
``params``), then proposes one value per sheet parameter, then ``set_structure``
assembles the tree and ``final_result`` answers. A proposal names only the
parameters the sheet listed, so a name a site does not publish is never sent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from veupathdb.domain.strategy import CombineOp

from strategist.domain.strategy.operational_spec import StructureNode
from strategist_scripted.models.site_values import ParamValues


@dataclass(frozen=True)
class SearchWhy:
    """Why a criterion runs its search, when no parameter it sets decides."""

    basis: str
    term: str
    reason: str


@dataclass(frozen=True)
class CriterionSpec:
    criterion_id: str
    text: str
    search_name: str
    role: str = "filter"
    # Only the names the sheet lists are proposed; a sheet name absent here is
    # proposed as null, so the search default applies.
    values: ParamValues = field(default_factory=dict)
    # A parameter valued with another organism than ``site_organism``, read
    # from this criterion's own sheet when it is proposed.
    alt_param: str | None = None
    # The site's organism, proposed on the parameter the pinned sheet marks as
    # the organism when ``values`` leaves that parameter unvalued.
    site_organism: str = ""
    # Whether that other organism shares the genus of ``site_organism``.
    alt_same_genus: bool = True
    # A parameter valued with the first of ``outside_choices`` its sheet does
    # not list, so the value is one the site does not reach.
    outside_param: str | None = None
    outside_choices: tuple[str, ...] = ()
    why: SearchWhy | None = None
    # The requirement values the criterion answers, linked by the number the
    # pinned list holds each under. A value the list lacks links nothing.
    answers: tuple[str, ...] = ()


def leaf(crit: CriterionSpec) -> StructureNode:
    return StructureNode(kind="leaf", criterion_id=crit.criterion_id)


def combine(
    operator: CombineOp, left: StructureNode, right: StructureNode
) -> StructureNode:
    return StructureNode(kind="combine", operator=operator, inputs=[left, right])


def transform(crit: CriterionSpec, source: StructureNode) -> StructureNode:
    return StructureNode(
        kind="transform", criterion_id=crit.criterion_id, inputs=[source]
    )


_NUMBERED = re.compile(r"^- (R\d+) \([^)]*\): (.+)$", re.MULTILINE)
