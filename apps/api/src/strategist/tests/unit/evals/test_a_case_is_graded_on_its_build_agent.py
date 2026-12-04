from __future__ import annotations

import datetime

import pytest

from strategist.domain.modes import BuildAgent
from strategist.evals.case import (
    CaseProvenance,
    CountSource,
    EvalCase,
    ExpectedOutcome,
    GatePlan,
    RecordedCount,
)
from strategist.evals.check_counts import CheckCounts
from strategist.evals.drift import classify, count_difference
from strategist.evals.scoring import ObservedOutcome, score_case
from strategist.evals.store import load_case

_ARMS: tuple[BuildAgent, ...] = ("pipeline", "single")
_PROTEIN_CODING = RecordedCount(
    count=5318, build="71", measured_on=datetime.date(2026, 9, 24)
)


def _case(expected: ExpectedOutcome, *, turns: int = 1) -> EvalCase:
    return EvalCase(
        name="a-case",
        turns=[f"message {index}" for index in range(turns)],
        site_id="plasmodb",
        assistant_id="strategist",
        rationale="pins an outcome",
        expected=expected,
        gates=GatePlan(policy="leave"),
        provenance=CaseProvenance(
            site="plasmodb",
            assistant="strategist",
            origin="cataloged-failure",
            reference="an-item.md",
            added_at="2026-12-04",
        ),
    )


def _fields(case: EvalCase, observed: ObservedOutcome) -> list[str]:
    return [difference.field for difference in score_case(case, observed).differences]


def _pipeline_only() -> EvalCase:
    return _case(
        ExpectedOutcome(
            builds_strategy=True,
            verified=True,
            passed_checks=2,
            failed_checks=0,
            unexpressed_requirements=0,
        )
    )


@pytest.mark.parametrize(
    ("agent", "fields"),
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
    agent: BuildAgent, fields: list[str]
) -> None:
    observed = ObservedOutcome(
        built_strategy=True,
        build_agent=agent,
        verified=None,
        checks=CheckCounts(passed=1, failed=1, unexpressed=2),
    )

    assert _fields(_pipeline_only(), observed) == fields


@pytest.mark.parametrize(
    ("agent", "fields"), [("pipeline", ["turnFactsMentions.0"]), ("single", [])]
)
def test_the_facts_part_wording_is_scored_on_the_pipeline_arm(
    agent: BuildAgent, fields: list[str]
) -> None:
    case = _case(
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

    assert _fields(case, observed) == fields


def test_the_facts_part_wording_passes_the_pipeline_arm_that_shows_it() -> None:
    case = _case(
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

    assert _fields(case, observed) == []


def test_a_facts_phrase_names_a_turn_the_case_has() -> None:
    with pytest.raises(ValueError, match="a facts phrase names turn 2"):
        _case(
            ExpectedOutcome(builds_strategy=True, turn_facts_mentions={2: ["x"]}),
            turns=2,
        )


def _count_case() -> EvalCase:
    return _case(
        ExpectedOutcome(
            builds_strategy=None,
            root_count=_PROTEIN_CODING,
            count_source=CountSource(
                built_structure="GenesByGeneType",
                read_names=["organism record", "genome statistics"],
            ),
        )
    )


_READ = (
    "P. falciparum 3D7 has 5,318 protein-coding genes, as the organism record "
    "on PlasmoDB lists them."
)


@pytest.mark.parametrize("agent", _ARMS)
def test_a_count_read_from_a_named_site_record_passes_and_builds_nothing(
    agent: BuildAgent,
) -> None:
    observed = ObservedOutcome(
        built_strategy=False, build_agent=agent, reply_text=_READ
    )

    assert (
        _fields(_count_case(), observed),
        classify(_count_case(), observed, "71", taxonomy=None),
        count_difference(_count_case(), observed, "71"),
    ) == ([], "pass", None)


@pytest.mark.parametrize(
    "reply",
    [
        "P. falciparum 3D7 has 5,318 protein-coding genes.",
        "P. falciparum 3D7 has about 5,300 genes, as its organism record lists.",
    ],
    ids=["no source", "another count"],
)
def test_a_read_count_with_no_source_or_another_count_fails(reply: str) -> None:
    observed = ObservedOutcome(built_strategy=False, reply_text=reply)

    assert _fields(_count_case(), observed) == ["countSource"]


def test_a_read_count_is_stated_with_or_without_its_thousands_mark() -> None:
    observed = ObservedOutcome(
        built_strategy=False,
        reply_text="The genome statistics give 5318 protein-coding genes.",
    )

    assert _fields(_count_case(), observed) == []


def test_a_built_count_runs_the_named_search_and_is_judged_for_drift() -> None:
    built = ObservedOutcome(
        built_strategy=True, structure="GenesByGeneType", root_count=5318
    )
    other = ObservedOutcome(
        built_strategy=True, structure="GenesByTaxon", root_count=5318
    )
    moved = built.model_copy(update={"root_count": 5400})

    assert (
        _fields(_count_case(), built),
        _fields(_count_case(), other),
        classify(_count_case(), moved, "72", taxonomy=None),
    ) == ([], ["countSource"], "pass")


def test_a_count_source_needs_the_count_it_answers() -> None:
    with pytest.raises(ValueError, match="a count source needs the recorded count"):
        ExpectedOutcome(
            builds_strategy=None,
            count_source=CountSource(
                built_structure="GenesByGeneType", read_names=["organism record"]
            ),
        )


@pytest.mark.parametrize(
    ("agent", "rows", "fields"),
    [
        ("pipeline", False, ["endsOn"]),
        ("pipeline", True, ["endsOn"]),
        ("single", False, ["endsOn"]),
        ("single", True, []),
    ],
)
def test_the_single_agent_asks_a_question_with_rows(
    agent: BuildAgent, rows: bool, fields: list[str]
) -> None:
    case = _case(ExpectedOutcome(builds_strategy=False, ends_on="consult"))
    observed = ObservedOutcome(
        built_strategy=False, build_agent=agent, ends_on="none", offered_rows=rows
    )

    assert _fields(case, observed) == fields


def test_a_consult_card_answers_a_consult_on_either_arm() -> None:
    case = _case(ExpectedOutcome(builds_strategy=False, ends_on="consult"))

    assert [
        _fields(
            case,
            ObservedOutcome(built_strategy=False, build_agent=agent, ends_on="consult"),
        )
        for agent in _ARMS
    ] == [[], []]


@pytest.mark.parametrize("name", ["a-count-question-is-a-build", "uat-s14-plasmodb"])
def test_the_count_cases_take_a_step_or_a_named_site_record(name: str) -> None:
    expected = load_case(name).expected

    assert (
        expected.builds_strategy,
        expected.structure,
        expected.verified,
        expected.root_count,
        expected.count_source,
    ) == (
        None,
        None,
        None,
        _PROTEIN_CODING,
        CountSource(
            built_structure="GenesByGeneType",
            read_names=["organism record", "organism page", "genome statistics"],
        ),
    )


def test_the_count_case_passes_the_read_the_single_agent_made() -> None:
    case = load_case("uat-s14-plasmodb")
    observed = ObservedOutcome(
        built_strategy=False, build_agent="single", reply_text=_READ, ends_on="none"
    )

    assert classify(case, observed, "71", taxonomy=None) == "pass"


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
