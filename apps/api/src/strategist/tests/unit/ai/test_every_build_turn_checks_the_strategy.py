from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import JsonValue
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.tools import DeferredToolRequests

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.check_strategy import check_before_the_reply
from strategist.domain.exchanges import Exchange
from strategist.domain.strategy.session import StrategySession
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai._strategy_judge import Judge, judged_context

ASKED_TO_BUILD = (
    "Find genes in Toxoplasma gondii ME49 that are expressed in oocysts and "
    "have a signal peptide."
)
COUNTED = (
    "I counted the search without adding it to your strategy: 421 genes have a "
    "signal peptide."
)
UNBUILT = "No step finds genes expressed in oocysts or with a signal peptide."
MISSING: dict[str, JsonValue] = {
    "matches_the_request": False,
    "mismatches": [
        {
            "kind": "missing_criterion",
            "detail": UNBUILT,
            "asks_the_strategy_to_hold_it": True,
        }
    ],
}


def _empty_context(judge: Judge, said: str) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        site_id="toxodb",
        user_prompt=said,
        strategy_session=StrategySession(site_id="toxodb"),
    )
    ctx.deps.state.turn_markers.rows_offered = True
    return replace(ctx, model=FunctionModel(judge.answer))


async def test_a_turn_that_wrote_nothing_hears_the_criterion_it_did_not_build() -> None:
    judge = Judge(MISSING)
    ctx = _empty_context(judge, ASKED_TO_BUILD)

    with pytest.raises(ModelRetry) as refused:
        await check_before_the_reply(ctx, COUNTED)

    assert UNBUILT in str(refused.value)
    [prompt] = judge.prompts
    assert ASKED_TO_BUILD in prompt
    assert prompt.endswith(
        f"Strategy on the site:\n(no step)\n\nThe assistant's reply:\n{COUNTED}"
    )
    assert ctx.deps.state.turn_markers.strategy_check_ran is True


async def test_a_turn_that_only_answered_a_question_ends_normally() -> None:
    judge = Judge({"matches_the_request": True})
    ctx = _empty_context(judge, "What does a signal peptide do?")
    answer = "A signal peptide sends the protein into the secretory pathway."

    assert await check_before_the_reply(ctx, answer) == answer
    assert len(judge.prompts) == 1


async def test_a_count_question_on_a_strategy_that_matches_ends_normally() -> None:
    judge = Judge({"matches_the_request": True})
    ctx = judged_context(judge)
    ctx.deps.state.domain.exchanges.append(
        Exchange(said="How many genes does the signal peptide step return?")
    )
    answer = "The signal peptide step returns 288 genes."

    assert await check_before_the_reply(ctx, answer) == answer


async def test_a_check_in_code_that_matches_marks_the_turn_checked() -> None:
    judge = Judge({"matches_the_request": True})
    ctx = judged_context(judge)
    answer = "The signal peptide step returns 288 genes."

    assert await check_before_the_reply(ctx, answer) == answer
    markers = ctx.deps.state.turn_markers
    assert (markers.strategy_check_ran, markers.strategy_checked) == (True, True)


async def test_a_mismatch_found_in_code_leaves_the_turn_unchecked() -> None:
    judge = Judge(MISSING)
    ctx = judged_context(judge)
    ctx.deps.state.turn_markers.strategy_checked = True

    with pytest.raises(ModelRetry):
        await check_before_the_reply(ctx, COUNTED)
    markers = ctx.deps.state.turn_markers
    assert (markers.strategy_check_ran, markers.strategy_checked) == (True, False)


async def test_a_criterion_is_sent_back_once_and_the_next_reply_stands() -> None:
    judge = Judge(MISSING)
    ctx = _empty_context(judge, ASKED_TO_BUILD)
    with pytest.raises(ModelRetry):
        await check_before_the_reply(ctx, COUNTED)
    ctx.deps.state.turn_markers.strategy_check_ran = False

    assert await check_before_the_reply(ctx, COUNTED) == COUNTED
    assert ctx.deps.state.turn_markers.unchecked_reply is True


async def test_a_turn_that_checked_already_is_not_checked_again() -> None:
    judge = Judge(MISSING)
    ctx = _empty_context(judge, ASKED_TO_BUILD)
    ctx.deps.state.turn_markers.strategy_check_ran = True

    assert await check_before_the_reply(ctx, COUNTED) == COUNTED
    assert judge.prompts == []


async def test_an_off_topic_turn_and_a_parked_card_are_not_checked() -> None:
    judge = Judge(MISSING)
    ctx = _empty_context(judge, ASKED_TO_BUILD)
    parked = DeferredToolRequests()

    assert await check_before_the_reply(ctx, parked) is parked
    ctx.deps.state.turn_markers.off_topic = True
    assert await check_before_the_reply(ctx, COUNTED) == COUNTED
    assert judge.prompts == []


NAMED = (
    "I could not build this: the site has no search for genes expressed in "
    "oocysts, so the strategy holds no step for it."
)
STATED: dict[str, JsonValue] = {
    "matches_the_request": False,
    "mismatches": [
        {
            "kind": "missing_criterion",
            "detail": UNBUILT,
            "asks_the_strategy_to_hold_it": True,
            "reply_states_it": True,
        }
    ],
}


async def test_a_reply_that_names_what_it_could_not_build_stands() -> None:
    judge = Judge(STATED)
    ctx = _empty_context(judge, ASKED_TO_BUILD)

    assert await check_before_the_reply(ctx, NAMED) == NAMED
    [prompt] = judge.prompts
    assert NAMED in prompt
    markers = ctx.deps.state.turn_markers
    assert (markers.strategy_check_ran, markers.strategy_checked) == (True, False)


async def test_a_reply_that_claims_the_unbuilt_request_is_sent_back() -> None:
    judge = Judge(MISSING)
    ctx = _empty_context(judge, ASKED_TO_BUILD)
    claimed = "Your strategy finds the oocyst genes with a signal peptide."

    with pytest.raises(ModelRetry) as refused:
        await check_before_the_reply(ctx, claimed)

    assert UNBUILT in str(refused.value)
    [prompt] = judge.prompts
    assert claimed in prompt
