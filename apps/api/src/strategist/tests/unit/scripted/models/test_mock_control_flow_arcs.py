"""The control-flow arcs play the calls their findings name."""

from __future__ import annotations

import pytest

from strategist.tests.unit.scripted.models._mock_pins import framed_pins
from strategist.tests.unit.scripted.models._mock_turns import (
    Scene,
    args_of,
    names,
    play,
)
from strategist_scripted.models.control_flow_arcs import READ_AGAIN_RECORDS
from strategist_scripted.models.site_values import SiteValues

SITES = ("plasmodb", "vectorbase")


@pytest.mark.parametrize("site_id", SITES)
def test_the_lead_reads_each_record_twice_then_answers(site_id: str) -> None:
    calls = play("lead", site_id, "List them again [[arc:read-again]]")

    genes = list(
        SiteValues.for_site(site_id).controls.positive_ids[:READ_AGAIN_RECORDS]
    )
    assert names(calls) == [
        *["read_gene_record"] * (2 * READ_AGAIN_RECORDS),
        "final_result",
    ]
    assert [a["gene_id"] for a in args_of(calls, "read_gene_record")] == genes * 2


@pytest.mark.parametrize("site_id", SITES)
def test_a_count_comparison_on_a_framed_thread_changes_no_step(site_id: str) -> None:
    calls = play(
        "lead",
        site_id,
        "How do the two counts compare? [[arc:count-comparison]]",
        scene=Scene(instructions=framed_pins()),
    )

    assert names(calls) == ["compare_search_variants", "final_result"]


_UNION_REFUSED = (
    "The structure is refused: a UNION joins step_signal, which the strategy "
    "holds, to c_membrane, which this turn adds, and the researcher stated no "
    "alternative that joins them."
)


@pytest.mark.parametrize("site_id", SITES)
def test_a_refused_union_ends_the_frame_pass_on_the_refusal(site_id: str) -> None:
    calls = play(
        "frame",
        site_id,
        "How does it compare? [[arc:union-refused]]",
        scene=Scene(refused={"set_structure": _UNION_REFUSED}),
    )

    assert names(calls)[-2:] == ["set_structure", "final_result"]
    assert calls[-1].args_as_dict() == {
        "disposition": "needs_research",
        "openQuestions": [],
    }


@pytest.mark.parametrize("site_id", SITES)
def test_the_lead_answers_a_refused_union_with_the_comparison(site_id: str) -> None:
    calls = play(
        "lead",
        site_id,
        "How does it compare? [[arc:union-refused]]",
        scene=Scene(instructions=framed_pins()),
    )

    assert names(calls) == [
        "edit_strategy",
        "compare_search_variants",
        "final_result",
    ]
