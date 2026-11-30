from __future__ import annotations

from strategist.ai.graph.state import PhaseDisposition, VerificationDigest
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_facts import turn_facts
from strategist.domain.caveats import RequirementGap
from strategist.domain.strategy.revision import strategy_revision
from strategist.tests.unit.ai.lead._turn_contract_cases import reading_deps


def _over_a_failed_check(deps: LeadDeps) -> LeadDeps:
    domain = deps.state.domain
    domain.record_verdict(
        VerificationDigest(
            disposition=PhaseDisposition.DONE,
            prose="Checked.",
            reason="The site serves no search for split genes.",
            success=False,
            gaps=[RequirementGap(text="split genes")],
        ),
        revision=strategy_revision(domain.answered_graph),
    )
    return deps


def test_a_strategy_turn_still_shows_the_failed_check() -> None:
    deps = _over_a_failed_check(reading_deps())

    assert turn_facts(deps).failed_check == (
        "The last check of this strategy failed: The site serves no search for "
        "split genes."
    )
