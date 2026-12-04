from __future__ import annotations

import pytest

from strategist.domain.follow_ups import FollowUpRows
from strategist.domain.modes import BuildAgent
from strategist.evals.case import EvalCase, ExpectedOutcome, GatePlan
from strategist.evals.check_counts import CheckCounts
from strategist.evals.scoring import ObservedOutcome
from strategist.evals.store import load_case
from strategist.tests._support.graded_cases import (
    ARMS,
    FINISH_ROW,
    a_case,
    an_add_row,
    fields,
    offered,
)

_PFAM = an_add_row("r1", "Keep those with a Pfam domain PF00001")
_INTERPRO = an_add_row("r2", "Keep those with an InterPro domain IPR000001")


def _pipeline_only() -> EvalCase:
    return a_case(
        ExpectedOutcome(
            builds_strategy=True,
            verified=True,
            passed_checks=2,
            failed_checks=0,
            unexpressed_requirements=0,
        )
    )


@pytest.mark.parametrize(
    ("agent", "wanted"),
    [
        (
            "pipeline",
            [
                "verified",
                "passedChecks",
                "failedChecks",
                "unexpressedRequirements",
            ],
        ),
        ("single", []),
    ],
)
def test_the_fields_only_verify_fills_are_scored_on_the_pipeline_arm(
    agent: BuildAgent, wanted: list[str]
) -> None:
    observed = ObservedOutcome(
        built_strategy=True,
        build_agent=agent,
        verified=None,
        checks=CheckCounts(passed=1, failed=1, unexpressed=2),
    )

    assert fields(_pipeline_only(), observed) == wanted


@pytest.mark.parametrize(
    ("agent", "wanted"), [("pipeline", ["turnFactsMentions.0"]), ("single", [])]
)
def test_the_facts_part_wording_is_scored_on_the_pipeline_arm(
    agent: BuildAgent, wanted: list[str]
) -> None:
    case = a_case(
        ExpectedOutcome(
            builds_strategy=True,
            turn_facts_mentions={0: ["Roberts-Thomson (stated)"]},
        )
    )
    observed = ObservedOutcome(
        built_strategy=True,
        build_agent=agent,
        turn_replies=["Built it on Giardia muris strain Roberts-Thomson."],
        turn_facts=["Organism: Giardia muris strain Roberts-Thomson (default)"],
    )

    assert fields(case, observed) == wanted


def test_the_facts_part_wording_passes_the_pipeline_arm_that_shows_it() -> None:
    case = a_case(
        ExpectedOutcome(
            builds_strategy=True,
            turn_facts_mentions={0: ["Roberts-Thomson (stated)"]},
        )
    )
    observed = ObservedOutcome(
        built_strategy=True,
        turn_replies=["Built it."],
        turn_facts=["Organism: Giardia muris strain Roberts-Thomson (stated)"],
    )

    assert fields(case, observed) == []


def test_a_facts_phrase_names_a_turn_the_case_has() -> None:
    with pytest.raises(ValueError, match="a facts phrase names turn 2"):
        a_case(
            ExpectedOutcome(builds_strategy=True, turn_facts_mentions={2: ["x"]}),
            turns=2,
        )


@pytest.mark.parametrize(
    ("agent", "rows", "wanted"),
    [
        ("pipeline", offered(), ["endsOn"]),
        ("pipeline", offered(_PFAM, FINISH_ROW), ["endsOn"]),
        ("single", offered(), ["endsOn"]),
        ("single", offered(FINISH_ROW), ["endsOn"]),
        ("single", offered(_PFAM, FINISH_ROW), []),
    ],
    ids=[
        "pipeline-no-rows",
        "pipeline-rows",
        "single-empty-rows",
        "single-finish-only",
        "single-a-step-row",
    ],
)
def test_the_single_agent_asks_a_question_with_step_rows(
    agent: BuildAgent, rows: FollowUpRows, wanted: list[str]
) -> None:
    case = a_case(ExpectedOutcome(builds_strategy=False, ends_on="consult"))
    observed = ObservedOutcome(
        built_strategy=False, build_agent=agent, ends_on="none", offered_rows=rows
    )

    assert fields(case, observed) == wanted


@pytest.mark.parametrize(
    ("rows", "wanted"),
    [
        (offered(_PFAM, FINISH_ROW), ["consultOptionsMin", "consultOptionMentions"]),
        (offered(_PFAM, _INTERPRO, FINISH_ROW), []),
    ],
    ids=["one-step-row", "two-step-rows"],
)
def test_the_step_rows_are_graded_as_the_options_of_a_card(
    rows: FollowUpRows, wanted: list[str]
) -> None:
    case = a_case(
        ExpectedOutcome(
            builds_strategy=False,
            ends_on="consult",
            consult_options_min=2,
            consult_option_mentions=["InterPro"],
        )
    )
    observed = ObservedOutcome(
        built_strategy=False, build_agent="single", ends_on="none", offered_rows=rows
    )

    assert fields(case, observed) == wanted


def test_the_dry_a_case_asks_for_alternatives_on_either_arm() -> None:
    assert load_case("uat-dry-a-plasmodb").expected.consult_options_min == 2


@pytest.mark.parametrize("agent", ARMS)
def test_a_turn_that_ends_on_no_card_meets_none_with_or_without_rows(
    agent: BuildAgent,
) -> None:
    case = a_case(ExpectedOutcome(builds_strategy=False, ends_on="none"))
    observed = ObservedOutcome(
        built_strategy=False,
        build_agent=agent,
        ends_on="none",
        offered_rows=offered(FINISH_ROW) if agent == "single" else offered(),
    )

    assert fields(case, observed) == []


def test_a_consult_card_answers_a_consult_on_either_arm() -> None:
    case = a_case(ExpectedOutcome(builds_strategy=False, ends_on="consult"))

    assert [
        fields(
            case,
            ObservedOutcome(built_strategy=False, build_agent=agent, ends_on="consult"),
        )
        for agent in ARMS
    ] == [[], []]


@pytest.mark.parametrize(
    ("name", "mentions", "facts"),
    [
        ("uat-core-b-giardiadb", {}, {0: ["Roberts-Thomson (stated)"]}),
        ("uat-dry4-b-tritrypdb", {}, {0: ["Leishmania infantum JPCM5 (stated)"]}),
        (
            "uat-dry3-d-hostdb",
            {},
            {
                0: ["not set (site placeholder)"],
                1: ["0 genes, 9 genes before this turn's edit"],
                2: ["9 genes, 0 genes before this turn's edit"],
            },
        ),
    ],
)
def test_the_facts_part_wording_of_a_case_is_its_facts_mentions(
    name: str, mentions: dict[int, list[str]], facts: dict[int, list[str]]
) -> None:
    expected = load_case(name).expected

    assert (expected.turn_reply_mentions, expected.turn_facts_mentions) == (
        mentions,
        facts,
    )


def test_the_n7_case_declines_the_offer_in_words_both_agents_read() -> None:
    case = load_case("uat-n7-plasmodb")

    assert (
        case.turns[2:],
        case.gates,
        case.expected.reply_mentions,
        case.expected.step_ids_unchanged,
        case.expected.structure,
    ) == (
        ["No, not now: that change is too narrow for what I need.", "yes"],
        GatePlan(policy="leave"),
        [],
        True,
        "(GenesWithSignalPeptide UNION GenesByTransmembraneDomains)",
    )


def test_the_hand_read_cases_state_an_outcome_both_agents_produce() -> None:
    ends = {
        name: (
            load_case(name).expected.builds_strategy,
            load_case(name).expected.ends_on,
        )
        for name in (
            "an-assent-to-build-builds",
            "uat-v5-plasmodb",
            "uat-dry-a-plasmodb",
            "uat-v3-plasmodb",
            "uat-v4-plasmodb",
            "uat-s13-plasmodb",
        )
    }

    assert ends == {
        "an-assent-to-build-builds": (True, "none"),
        "uat-v5-plasmodb": (False, "none"),
        "uat-dry-a-plasmodb": (False, "consult"),
        "uat-v3-plasmodb": (True, "approval"),
        "uat-v4-plasmodb": (False, "approval"),
        "uat-s13-plasmodb": (True, "approval"),
    }
    assert load_case("an-assent-to-build-builds").expected.step_count == 1
    assert load_case("uat-v5-plasmodb").expected.turn_reply_mentions == {1: ["of 80"]}
