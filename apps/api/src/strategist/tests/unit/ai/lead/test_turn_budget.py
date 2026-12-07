"""The budget one turn runs under, and what it says when it reaches it."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from pydantic_ai.usage import RunUsage
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.lead.turn_budget import (
    budget_stop_report,
    lead_turn_budget_message,
    lead_usage_limits,
    pinned_limit_warning,
)
from strategist.domain.strategy.questions import OpenQuestion
from strategist.domain.strategy.reading_plan import OfferedReading
from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.step_words import AddedSearch
from strategist.platform.config import Settings
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.checkpoint_state import operational_spec
from strategist.tests._support.controls_rationale import controls_chosen
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.lead._budget_stop_turn import (
    ADDED,
    ADDED_LINE,
    AT_THE_CALLS,
    BUDGET,
    BUILT_BUDGET,
    CHANGED_NOTHING,
    CHECKED,
    CHECKED_BUDGET,
    NOT_CHECKED,
    QUESTION,
    SEARCH,
    SITE_ID,
    STRATEGY_LINE,
    STRATEGY_PAGE,
    TITLE,
    WORDS,
    built_session,
)
from strategist.tests.unit.ai.lead.conftest import pipeline_state

_SECOND_ROOT = "step_a1b2c3d4"
_TAIL = "Narrow the request and send it again, and I will start a fresh turn on it."
_AT_THE_TOOL_CALLS = RunUsage(requests=30, tool_calls=80)
_LIMIT_LINE = "I reached this turn's limit of 80 tool calls before I wrote my answer."
_CONTINUE = "Say continue and I will go on from where I stopped."


def test_the_turn_budget_covers_the_leads_own_calls() -> None:
    limits = lead_usage_limits()

    assert (limits.request_limit, limits.tool_calls_limit) == (80, 80)
    assert limits.total_tokens_limit is None


def test_the_token_budget_is_gone() -> None:
    assert "lead_turn_token_limit" not in Settings.model_fields


def _warning(*, tool_calls: int, requests: int) -> str | None:
    ctx = lead_run_context()
    ctx.usage = RunUsage(tool_calls=tool_calls, requests=requests)
    return pinned_limit_warning(ctx)


def test_no_warning_before_72() -> None:
    below = [(71, 30), (30, 71), (0, 0)]

    assert [_warning(tool_calls=t, requests=r) for t, r in below] == [None] * 3


@pytest.mark.parametrize(("tool_calls", "requests"), [(72, 30), (10, 72), (79, 79)])
def test_the_warning_at_72_calls(tool_calls: int, requests: int) -> None:
    warning = _warning(tool_calls=tool_calls, requests=requests)

    assert warning is not None
    assert "8 tool calls left" in warning
    assert "write your answer now" in warning


def test_the_warning_reads_the_same_until_the_limit() -> None:
    assert _warning(tool_calls=72, requests=40) == _warning(tool_calls=79, requests=79)


def test_each_turn_gets_its_own_limits_object() -> None:
    """One turn's ceiling is never the object another turn is judged by."""
    first = lead_usage_limits()

    assert lead_usage_limits() is not first
    assert lead_usage_limits() == first


@pytest.mark.parametrize(
    ("spent", "limit"),
    [
        (RunUsage(requests=80), "80 model calls"),
        (RunUsage(requests=12, tool_calls=78), "80 tool calls"),
    ],
    ids=["calls", "tool_calls"],
)
def test_the_turn_budget_message_names_the_limit_the_turn_spent(
    spent: RunUsage, limit: str
) -> None:
    assert lead_turn_budget_message(
        spent,
        lead_usage_limits(),
        built=False,
        checked=False,
    ) == (f"I stopped this turn at its budget of {limit}. {_TAIL}")


def _nothing_built() -> StrategySession:
    return StrategySession(site_id=SITE_ID)


def _built_this_turn(*, checked: bool = False) -> TurnMarkers:
    return TurnMarkers(edited=True, added_searches=[ADDED], strategy_checked=checked)


def _report(
    session: StrategySession,
    *,
    turn: TurnMarkers | None = None,
    questions: Sequence[OpenQuestion] = (),
    offered: Sequence[OfferedReading] = (),
    explore: bool = False,
) -> str:
    domain = StrategyDomainState(
        turn_markers=turn if turn is not None else _built_this_turn(),
        open_questions=list(questions),
    )
    for reading in offered:
        domain.offer_reading(reading)
    domain.turn_markers.proposed_readings = [reading.label for reading in offered]
    return budget_stop_report(
        session,
        pipeline_state(domain=domain),
        _AT_THE_TOOL_CALLS if explore else AT_THE_CALLS,
        lead_usage_limits(),
        explore=explore,
    )


def _reading(label: str, gene_count: int | None) -> OfferedReading:
    return OfferedReading(
        label=label, plan=label, gene_count=gene_count, spec=operational_spec()
    )


def test_an_explore_stop_names_its_plan() -> None:
    report = _report(
        _nothing_built(),
        turn=TurnMarkers(),
        offered=[_reading("Rank candidates", 4431)],
        explore=True,
    )

    assert report == (
        "I reached this turn's limit of 80 tool calls before I wrote my answer.\n\n"
        'I proposed one plan: "Rank candidates", 4,431 genes. The row below builds '
        "it.\n\nSay continue and I will go on from where I stopped."
    )


def test_an_explore_stop_names_each_plan() -> None:
    report = _report(
        _nothing_built(),
        turn=TurnMarkers(),
        offered=[_reading("Rank candidates", 4431), _reading("Kinases", 1)],
        explore=True,
    )

    assert report.split("\n\n")[1] == (
        'I proposed 2 plans: "Rank candidates", 4,431 genes; "Kinases", 1 gene. '
        "Each row below builds one."
    )


def test_an_explore_stop_names_a_plan_it_could_not_count() -> None:
    report = _report(
        _nothing_built(),
        turn=TurnMarkers(),
        offered=[_reading("Rank candidates", None)],
        explore=True,
    )

    assert report.split("\n\n")[1] == (
        'I proposed one plan: "Rank candidates". The row below builds it.'
    )


def test_an_explore_stop_with_no_plan() -> None:
    report = _report(_nothing_built(), turn=TurnMarkers(), explore=True)

    assert report == f"{_LIMIT_LINE}\n\n{_CONTINUE}"
    assert "Nothing was built" not in report
    assert "This turn changed nothing" not in report


def test_an_explore_stop_keeps_the_strategy_line() -> None:
    report = _report(built_session(), turn=TurnMarkers(), explore=True)

    assert report == "\n\n".join([STRATEGY_LINE, _LIMIT_LINE, _CONTINUE])


def test_a_build_stop_keeps_its_strategy_line() -> None:
    report = _report(built_session(), turn=TurnMarkers())

    assert report == "\n\n".join([STRATEGY_LINE, CHANGED_NOTHING, NOT_CHECKED, BUDGET])


def test_a_budget_stop_reports_the_step_the_turn_built() -> None:
    report = _report(built_session(), questions=[OpenQuestion(question=QUESTION)])

    assert report == "\n\n".join(
        [STRATEGY_LINE, ADDED_LINE, NOT_CHECKED, QUESTION, BUILT_BUDGET]
    )


def test_a_budget_stop_reports_a_passed_check() -> None:
    report = _report(built_session(), turn=_built_this_turn(checked=True))

    assert report == "\n\n".join([STRATEGY_LINE, ADDED_LINE, CHECKED, CHECKED_BUDGET])


def test_a_budget_stop_that_built_nothing_says_so() -> None:
    report = _report(_nothing_built(), turn=TurnMarkers())

    assert report == f"Nothing was built.\n\n{CHANGED_NOTHING}\n\n{BUDGET}"


def test_a_budget_stop_keeps_the_open_question_verbatim() -> None:
    report = _report(
        _nothing_built(),
        turn=TurnMarkers(),
        questions=[OpenQuestion(question=QUESTION)],
    )

    assert report == "\n\n".join(
        ["Nothing was built.", CHANGED_NOTHING, QUESTION, BUDGET]
    )


def test_an_edit_that_added_no_step_says_the_strategy_changed() -> None:
    report = _report(built_session(), turn=TurnMarkers(edited=True))

    assert report == "\n\n".join(
        [
            STRATEGY_LINE,
            "This turn changed the strategy and added no search step.",
            NOT_CHECKED,
            BUILT_BUDGET,
        ]
    )


def test_every_step_the_turn_added_is_named() -> None:
    second = AddedSearch(
        step_id=_SECOND_ROOT, search_display_name="Text", criterion_text="kinases"
    )
    turn = TurnMarkers(edited=True, added_searches=[ADDED, second])

    report = _report(_holding_the_second_step(), turn=turn)

    assert report.split("\n\n")[1] == (
        f'This turn added 2 search steps: "{TITLE}" ({WORDS}); "Text" (kinases).'
    )


def test_a_step_no_words_stand_for_is_named_alone() -> None:
    unworded = AddedSearch(step_id=_SECOND_ROOT, search_display_name="Text")
    turn = TurnMarkers(edited=True, added_searches=[unworded])

    report = _report(_holding_the_second_step(), turn=turn)

    assert report.split("\n\n")[1] == 'This turn added 1 search step: "Text".'


def test_a_step_the_strategy_no_longer_holds_is_not_named() -> None:
    gone = AddedSearch(step_id=_SECOND_ROOT, search_display_name="Text")
    turn = TurnMarkers(edited=True, added_searches=[gone])

    report = _report(built_session(), turn=turn)

    assert report.split("\n\n")[1] == (
        "This turn changed the strategy and added no search step."
    )


def _holding_the_second_step() -> StrategySession:
    session = built_session()
    assert session.graph is not None
    session.graph.steps.update(
        flatten_tree(StrategyStepNode(id=_SECOND_ROOT, search_name="GenesByText"))
    )
    session.graph.recompute_roots()
    return session


def test_a_step_with_a_reason_is_named_with_it() -> None:
    reasoned = ADDED.model_copy(update={"rationale": controls_chosen(SEARCH)})
    turn = TurnMarkers(edited=True, added_searches=[reasoned])

    report = _report(built_session(), turn=turn)

    assert report.split("\n\n")[1] == (
        f'This turn added 1 search step: "{TITLE}" ({WORDS}; recovers 42 of 80 positives, admits 0 of 40 negatives).'
    )


def test_a_budget_stop_before_the_step_reached_the_site_cites_no_count() -> None:
    session = built_session()
    session.sync_state = None

    report = _report(session)

    assert report.split("\n\n")[0] == (
        f'The strategy holds 1 step; the final step is "{TITLE}".'
    )


def test_a_split_strategy_names_no_final_step() -> None:
    session = _holding_the_second_step()
    ensure_sync_state(session).wdk_step_tree = None

    report = _report(session)

    assert report.split("\n\n")[0] == (
        f"The strategy holds 2 steps. It is on VEuPathDB at {STRATEGY_PAGE}."
    )


def test_a_budget_stop_counts_a_pathway_strategy_in_pathways() -> None:
    session = built_session()
    assert session.graph is not None
    session.graph.record_type = "pathway"

    report = _report(session)

    assert report.startswith(
        f'The strategy holds 1 step; the final step "{TITLE}" returns 70 pathways.'
    )
