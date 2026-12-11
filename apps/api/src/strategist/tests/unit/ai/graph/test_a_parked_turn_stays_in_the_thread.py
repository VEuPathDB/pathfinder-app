from __future__ import annotations

from typing import Any

import pytest
from assistant_core.graph import approvals
from assistant_core.graph.turn_state import (
    DurableTaskResult,
    PendingApproval,
    PendingDurableCall,
)
from langgraph.types import Command
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded

from strategist.ai.graph import explore_node
from strategist.tests._support.explore_turns import (
    explore_state,
    run_explore,
    update_of,
)
from strategist.tests.unit.ai.graph._thread_turns import (
    ASK,
    ASKED,
    CRUNCH,
    OVERVIEW,
    PAPER,
    Played,
    Reads,
    asked_by,
    called,
    next_turn,
    overview_call,
    play_turns,
    read_turns,
    returned,
    stored_of,
    texts,
    unpaired,
)
from strategist_scripted.models.measured import SCRIPTED_SUMMARY


@pytest.fixture
def played(monkeypatch: pytest.MonkeyPatch) -> Played:
    return play_turns(monkeypatch)


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch, played: Played) -> Reads:
    return read_turns(monkeypatch, played)


def _parked(command: Command[Any]) -> PendingApproval:
    match update_of(command):
        case {"pending_approval": PendingApproval() as card}:
            return card
        case other:
            pytest.fail(f"the turn parked no card: {other!r}")


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_parked_card_resumes_from_its_own_history(
    played: Played, reads: Reads, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_node, "compaction_target", lambda _model_id: 5_500)
    papers = [ToolCallPart(PAPER, {"paper_id": f"p{n}"}, f"t1-p{n}") for n in range(6)]
    asked = ToolCallPart(ASK, {"question": "Read the account?"}, "t1-ask")
    played.play(*papers, asked)
    parking = await run_explore(explore_state("Read my papers"))
    card = _parked(parking)
    played.play(ASKED)

    resumed = await run_explore(
        next_turn(
            "Read my papers",
            parking,
            pending_approval=card,
            approval_responses={
                asked.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
            },
        )
    )

    stored = stored_of(resumed)
    assert SCRIPTED_SUMMARY in str(approvals.resume_history(card))
    assert SCRIPTED_SUMMARY in str(played.opened(1))
    assert returned(played.opened(1))[-1] == asked.tool_call_id
    assert ASK not in called(stored_of(parking))
    assert (called(stored).count(ASK), returned(stored).count("t1-ask")) == (1, 1)
    assert unpaired(stored) == []


_ACCOUNT_PROMPT = "Compare my saved strategies with this one"


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_message_typed_over_a_card_reads_the_turn_it_left(
    played: Played, reads: Reads
) -> None:
    asked = ToolCallPart(ASK, {"question": "Read the account?"}, "t1-ask")
    played.play(overview_call("t1-c1"), asked)
    parking = await run_explore(explore_state(_ACCOUNT_PROMPT))
    played.play(asked_by("t2-asked"))

    await run_explore(
        next_turn("only the PlasmoDB ones", parking, pending_approval=_parked(parking))
    )

    opened = played.opened(1)
    assert (reads.calls, texts(opened).count(_ACCOUNT_PROMPT)) == (1, 1)
    assert (called(opened), returned(opened)) == ([OVERVIEW], ["t1-c1"])
    assert unpaired(opened) == []


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_an_answered_card_holds_its_turn_once(
    played: Played, reads: Reads
) -> None:
    asked = ToolCallPart(ASK, {"question": "Read the account?"}, "t1-ask")
    played.play(overview_call("t1-c1"), asked)
    parking = await run_explore(explore_state(_ACCOUNT_PROMPT))
    played.play(asked_by("t1-asked"))

    resumed = await run_explore(
        next_turn(
            _ACCOUNT_PROMPT,
            parking,
            pending_approval=_parked(parking),
            approval_responses={
                asked.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
            },
        )
    )

    stored = stored_of(resumed)
    assert reads.calls == 1
    assert texts(stored).count(_ACCOUNT_PROMPT) == 1
    assert returned(stored) == ["t1-c1", "t1-ask", "t1-asked"]
    assert unpaired(stored) == []


def _parked_task(command: Command[Any]) -> PendingDurableCall:
    match update_of(command):
        case {"pending_durable_call": PendingDurableCall() as parked}:
            return parked
        case other:
            pytest.fail(f"the turn parked no task: {other!r}")


@pytest.mark.foreign_tool_names("the turn runs on a toolset of test reads")
async def test_a_turn_between_a_task_and_its_answer_stays_in_the_thread(
    played: Played, reads: Reads
) -> None:
    crunched = ToolCallPart(CRUNCH, {"samples": "febrile"}, "t1-crunch")
    played.play(overview_call("t1-c1"), crunched)
    parking = await run_explore(explore_state("Compare the febrile samples"))
    task = _parked_task(parking)
    played.play(asked_by("t2-asked"))
    between = await run_explore(
        next_turn("What does that search take?", parking, pending_durable_call=task)
    )
    played.play(asked_by("t1-asked"))
    assert "pending_durable_call" not in update_of(between)

    answered = await run_explore(
        next_turn(
            "",
            between,
            pending_durable_call=task,
            durable_result=DurableTaskResult(
                task_id=reads.task, status="success", result={"retained": 12}
            ),
        )
    )

    stored = stored_of(answered)
    assert returned(stored) == ["t1-c1", "t2-asked", "t1-crunch", "t1-asked"]
    assert unpaired(stored) == []
    assert texts(stored).count("What does that search take?") == 1
    assert texts(stored).count("Compare the febrile samples") == 1
    assert texts(stored).count("The task from an earlier message finished.") == 1
