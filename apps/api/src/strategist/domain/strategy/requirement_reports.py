"""What a framing pass reports about a requirement the strategy does not answer
as asked. A report names the requirement by its number in the list the pass reads."""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from assistant_core.platform.pydantic_base import computed
from pydantic import Field, model_validator
from veupathdb.model import CamelModel

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)


class RequirementProblem(StrEnum):
    SITE_HAS_NO_SEARCH = "site_has_no_search"
    STAND_IN_BOUND = "stand_in_bound"
    NEEDS_THE_ANALYSIS_WORKFLOW = "needs_the_analysis_workflow"
    REQUEST_LEAVES_IT_OPEN = "request_leaves_it_open"
    ANOTHER_SITE_ANSWERS = "another_site_answers"
    SITE_REFUSED_THE_SEARCH = "site_refused_the_search"


class RequirementReport(CamelModel):
    requirement: str = Field(
        description=(
            "The number of the requirement, such as R2, from 'Requirements the "
            "researcher stated' in your instructions."
        )
    )
    problem: RequirementProblem = Field(
        description=(
            "site_has_no_search: no search on this site can answer it, and "
            "nothing is bound for it. stand_in_bound: you bound the nearest "
            "search in its place, and it is not what was asked. "
            "needs_the_analysis_workflow: it changes or needs a study analysis "
            "that only the Lead's analysis tools write. request_leaves_it_open: "
            "the request does not give a value a parameter needs, and you ask "
            "for it in open_questions. another_site_answers: no search on this "
            "site can state it, a search on the site you name in `site` can, "
            "and nothing is bound for it. site_refused_the_search: a search on "
            "this site answers it, the site refused to run that search, which "
            "you name in `search`, and nothing is bound for it."
        )
    )
    site: str = Field(
        default="",
        description=(
            "Only for another_site_answers: the id of the site whose search "
            "answers it, such as orthomcl."
        ),
    )

    search: str = Field(
        default="",
        description=(
            "Only for site_refused_the_search: the name of the search the site "
            "refused to run, such as MapProteinsByDiamond."
        ),
    )

    @model_validator(mode="after")
    def _a_search_and_a_site_only_where_the_problem_takes_them(
        self,
    ) -> RequirementReport:
        if self.problem is not RequirementProblem.SITE_REFUSED_THE_SEARCH:
            self.search = ""
        if self.problem is not RequirementProblem.ANOTHER_SITE_ANSWERS:
            self.site = ""
        return self


_WHAT_THE_LEAD_DOES = {
    RequirementProblem.SITE_HAS_NO_SEARCH: (
        "The site has no search for it. The card asks whether to drop it; say "
        "what the site lacks."
    ),
    RequirementProblem.STAND_IN_BOUND: (
        "A nearby search stands in its place. Name the stand-in and say it is "
        "not what was asked."
    ),
    RequirementProblem.NEEDS_THE_ANALYSIS_WORKFLOW: (
        "A framing pass cannot write an analysis. Do it with your analysis tools."
    ),
    RequirementProblem.REQUEST_LEAVES_IT_OPEN: (
        "The request gives no value for it. The card asks for the value."
    ),
    RequirementProblem.ANOTHER_SITE_ANSWERS: (
        "Another site answers it. FRAME's summary carries the sentence that opens "
        "a conversation there; give it word for word and ask nothing about it."
    ),
    RequirementProblem.SITE_REFUSED_THE_SEARCH: (
        "The site has a search for it and failed to run it. The card asks whether "
        "to keep it for a later try; say the site failed, never that it lacks the search."
    ),
}


class ReportedRequirement(CamelModel):
    """A report as the Lead reads it: the requirement in the words the thread holds."""

    requirement: str
    problem: RequirementProblem

    @computed
    def what_to_do(self) -> str:
        """What the Lead does about this problem."""
        return _WHAT_THE_LEAD_DOES[self.problem]


def numbered_requirements(requirements: Sequence[Constraint]) -> dict[str, Constraint]:
    """Each requirement the researcher stated, then each record type the thread
    assumed, under the number a pass reads."""
    stated = [c for c in requirements if c.source is ConstraintSource.USER_EXPLICIT]
    assumed = [
        c
        for c in requirements
        if c.source is not ConstraintSource.USER_EXPLICIT
        and c.kind is ConstraintKind.RECORD_TYPE
    ]
    return {f"R{number}": c for number, c in enumerate([*stated, *assumed], start=1)}


def stated_numbers(requirements: Sequence[Constraint]) -> list[str]:
    return [
        number
        for number, c in numbered_requirements(requirements).items()
        if c.source is ConstraintSource.USER_EXPLICIT
    ]


def _kind_of(c: Constraint) -> str:
    return ", ".join(
        [
            c.kind.value,
            *([] if c.side is None else [f"{c.side} bound"]),
            *([] if c.source is ConstraintSource.USER_EXPLICIT else ["assumed"]),
        ]
    )


def requirements_block(requirements: Sequence[Constraint]) -> str | None:
    """The numbered list a pass reads, or None when it numbers nothing."""
    numbered = numbered_requirements(requirements)
    if not numbered:
        return None
    lines = [
        f"- {number} ({_kind_of(c)}): {c.requested_value}"
        for number, c in numbered.items()
    ]
    return "\n".join(["## Requirements the researcher stated", *lines])


def _held_reports(
    reports: Sequence[RequirementReport], requirements: Sequence[Constraint]
) -> list[tuple[RequirementReport, Constraint]]:
    numbered = numbered_requirements(requirements)
    return [
        (report, numbered[report.requirement])
        for report in reports
        if report.requirement in numbered
        and not (
            report.problem is RequirementProblem.REQUEST_LEAVES_IT_OPEN
            and numbered[report.requirement].organism is not None
        )
    ]


def reported_requirements(
    reports: Sequence[RequirementReport],
    requirements: Sequence[Constraint],
    problem: RequirementProblem,
) -> list[Constraint]:
    """The held requirements the reports name with this problem."""
    return [
        requirement
        for report, requirement in _held_reports(reports, requirements)
        if report.problem is problem
    ]


def refused_requirements(
    reports: Sequence[RequirementReport], requirements: Sequence[Constraint]
) -> list[tuple[Constraint, str]]:
    """Each held requirement a report says the site refused to run a search for,
    with that search."""
    return [
        (requirement, report.search)
        for report, requirement in _held_reports(reports, requirements)
        if report.problem is RequirementProblem.SITE_REFUSED_THE_SEARCH
    ]


def unlisted_numbers(
    named: Sequence[str], requirements: Sequence[Constraint]
) -> list[str]:
    numbered = numbered_requirements(requirements)
    return [number for number in named if number not in numbered]


def unlisted_numbers_sentence(
    argument: str, named: Sequence[str], requirements: Sequence[Constraint]
) -> str | None:
    unlisted = unlisted_numbers(named, requirements)
    if not unlisted:
        return None
    holds = ", ".join(numbered_requirements(requirements)) or "none"
    return (
        f"{argument} names {unlisted}, which 'Requirements the researcher stated' "
        f"does not hold. It holds {holds}."
    )


def resolved_reports(
    reports: Sequence[RequirementReport], requirements: Sequence[Constraint]
) -> list[ReportedRequirement]:
    """Each report whose number the list holds, with the held words in its place.
    A named organism is a value the request states, so no report leaves it open."""
    return [
        ReportedRequirement(
            requirement=requirement.requested_value, problem=report.problem
        )
        for report, requirement in _held_reports(reports, requirements)
    ]
