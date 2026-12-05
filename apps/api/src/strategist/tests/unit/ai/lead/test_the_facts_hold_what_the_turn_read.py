"""The ids a listing of the turn returned are rows of its facts part, and a
note names each listed id by a reference that links its record."""

from __future__ import annotations

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.turn_facts import turn_facts
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests.unit.ai.lead.test_the_facts_hold_the_thread import (
    _joined_by_orthology,
)

# The four Hammondia genes the orthology join dropped, as the two listings read them.
_DROPPED = ["HHA_208730", "HHA_208740", "HHA_218310", "HHA_247195"]


def _listed_after_the_join() -> LeadDeps:
    deps = _joined_by_orthology()
    ensure_sync_state(deps.runtime.strategy_session).wdk_step_ids = {
        "step_hha": 227295480,
        "step_join": 227295700,
    }
    deps.state.user_prompt = (
        "Which four of the original 23 Hammondia genes dropped out of the result?"
    )
    deps.state.turn_markers.record_listed_genes(227295480, [*_DROPPED, "HHA_204530"])
    deps.state.turn_markers.record_listed_genes(227295700, ["HHA_204530"])
    return deps


def test_the_ids_a_listing_returned_are_rows_under_their_step() -> None:
    facts = turn_facts(_listed_after_the_join())

    lines = facts.lines()
    listed = [line for line in lines if line.startswith("Listed from")]
    assert listed == [
        f"Listed from GenesByText: {', '.join([*_DROPPED, 'HHA_204530'])}",
        "Listed from Intersect: HHA_204530",
    ]
    assert (lines.index(listed[0]), lines.index(listed[1])) == (1, 7)


# The 19 Hammondia genes the check listed from the join, and the five of them
# no sampled record showed.


def test_each_listed_id_links_to_its_record_page() -> None:
    [listed, _] = turn_facts(_listed_after_the_join()).listed

    assert [(r.record_id, r.url) for r in listed.records[:2]] == [
        ("HHA_208730", "https://qa.toxodb.org/toxo.qa/app/record/gene/HHA_208730"),
        ("HHA_208740", "https://qa.toxodb.org/toxo.qa/app/record/gene/HHA_208740"),
    ]
