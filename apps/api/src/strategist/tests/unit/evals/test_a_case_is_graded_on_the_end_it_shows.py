from __future__ import annotations

import pytest

from strategist.domain.follow_ups import FollowUpRows
from strategist.evals.case import ExpectedOutcome, GatePlan
from strategist.evals.scoring import ObservedOutcome
from strategist.evals.store import load_case
from strategist.tests._support.graded_cases import (
    FINISH_ROW,
    a_case,
    an_add_row,
    fields,
    offered,
)

_PFAM = an_add_row("r1", "Keep those with a Pfam domain PF00001")
_INTERPRO = an_add_row("r2", "Keep those with an InterPro domain IPR000001")


@pytest.mark.parametrize(
    ("rows", "wanted"),
    [
        (offered(), ["endsOn"]),
        (offered(FINISH_ROW), ["endsOn"]),
        (offered(_PFAM, FINISH_ROW), []),
    ],
    ids=["empty-rows", "finish-only", "a-step-row"],
)
def test_a_question_is_asked_with_step_rows(
    rows: FollowUpRows, wanted: list[str]
) -> None:
    case = a_case(ExpectedOutcome(builds_strategy=False, ends_on="consult"))
    observed = ObservedOutcome(built_strategy=False, ends_on="none", offered_rows=rows)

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
    observed = ObservedOutcome(built_strategy=False, ends_on="none", offered_rows=rows)

    assert fields(case, observed) == wanted


def test_the_dry_a_case_asks_for_alternatives() -> None:
    assert load_case("uat-dry-a-plasmodb").expected.consult_options_min == 2


@pytest.mark.parametrize("rows", [offered(), offered(FINISH_ROW)])
def test_a_turn_that_ends_on_no_card_meets_none_with_or_without_rows(
    rows: FollowUpRows,
) -> None:
    case = a_case(ExpectedOutcome(builds_strategy=False, ends_on="none"))
    observed = ObservedOutcome(built_strategy=False, ends_on="none", offered_rows=rows)

    assert fields(case, observed) == []


def test_a_consult_card_answers_a_consult() -> None:
    case = a_case(ExpectedOutcome(builds_strategy=False, ends_on="consult"))

    assert fields(case, ObservedOutcome(built_strategy=False, ends_on="consult")) == []


def test_the_n7_case_declines_the_offer_in_words() -> None:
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


def test_the_hand_read_cases_state_the_outcome_they_expect() -> None:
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
