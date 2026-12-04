"""A framing pass reports a requirement by its number in the list it was shown,
so the words of a report are the words the thread holds."""

from __future__ import annotations

from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.requirement_reports import (
    ReportedRequirement,
    RequirementProblem,
    numbered_requirements,
)


def _stated(kind: ConstraintKind, value: str) -> Constraint:
    return Constraint(
        kind=kind,
        label=value,
        requested_value=value,
        source=ConstraintSource.USER_EXPLICIT,
    )


_ORGANISM = _stated(ConstraintKind.ORGANISM, "P. falciparum 3D7")
_GPI = _stated(ConstraintKind.UNTYPED, "predicted GPI anchor")
_ASSUMED = Constraint(
    kind=ConstraintKind.COMBINATION,
    label="combination",
    requested_value="signal peptide AND GPI anchor",
)
_HELD = [_ORGANISM, _ASSUMED, _GPI]


def test_only_what_the_researcher_stated_is_numbered_in_the_order_held() -> None:
    assert numbered_requirements(_HELD) == {"R1": _ORGANISM, "R2": _GPI}


def test_each_report_tells_the_lead_what_to_do() -> None:
    told = {
        problem: ReportedRequirement(requirement="x", problem=problem).what_to_do
        for problem in RequirementProblem
    }

    assert told == {
        RequirementProblem.SITE_HAS_NO_SEARCH: (
            "The site has no search for it. The card asks whether to drop it; "
            "say what the site lacks."
        ),
        RequirementProblem.STAND_IN_BOUND: (
            "A nearby search stands in its place. Name the stand-in and say it "
            "is not what was asked."
        ),
        RequirementProblem.NEEDS_THE_ANALYSIS_WORKFLOW: (
            "A framing pass cannot write an analysis. Do it with your analysis tools."
        ),
        RequirementProblem.REQUEST_LEAVES_IT_OPEN: (
            "The request gives no value for it. The card asks for the value."
        ),
        RequirementProblem.ANOTHER_SITE_ANSWERS: (
            "Another site answers it. FRAME's summary carries the sentence that "
            "opens a conversation there; give it word for word and ask nothing "
            "about it."
        ),
        RequirementProblem.SITE_REFUSED_THE_SEARCH: (
            "The site has a search for it and failed to run it. The card asks "
            "whether to keep it for a later try; say the site failed, never that "
            "it lacks the search."
        ),
    }
