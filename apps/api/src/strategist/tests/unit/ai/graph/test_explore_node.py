from __future__ import annotations

from collections.abc import Sequence

import pytest
from assistant_core.graph.turn_state import PendingApproval
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.tools import DeferredToolRequests
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded

from strategist.ai.lead.lead_memory_tools import ask_about_the_preferences
from strategist.ai.single import rows
from strategist.domain.follow_ups import FollowUpRow
from strategist.domain.modes import SINGLE_PHASE
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    chunks_of,
    domain_of,
    explore_state,
    install_explore_doubles,
    run_explore,
    update_of,
)
from strategist.tests.unit.ai._row_catalog import install_row_catalog
from strategist.tests.unit.ai._single_turns import empty_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api
from strategist_scripted.models.played import FOLLOW_UP_QUESTION
from strategist_scripted.models.single_arcs import (
    ADD_ROW,
    BUILT_REPLY,
    KEEP_ROW,
    REMEMBER_ARC,
    REMEMBERED_REPLY,
    SINGLE_BUILD_ARC,
    SINGLE_ECHO,
)

_BUILD_PROMPT = f"Find protein-coding genes [[arc:{SINGLE_BUILD_ARC}]]"
_ECHO_PROMPT = "What is known about this family?"
_PREFERENCE_PROMPT = f"I always work with P. falciparum 3D7. [[arc:{REMEMBER_ARC}]]"


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    installed = install_explore_doubles(monkeypatch)
    install_stub_api(monkeypatch)
    install_row_catalog(monkeypatch)

    async def _uncounted(
        _ctx: object, stated: Sequence[FollowUpRow], _graph: object
    ) -> list[int | None]:
        return [None for _ in stated]

    monkeypatch.setattr(rows, "measured_counts", _uncounted)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: installed.payloads.append)
    return installed


def _rows(doubles: ExploreDoubles) -> list[tuple[str, str, int | None]]:
    [*_, last] = doubles.of_type("data-follow-ups")
    return [(r["kind"], r["label"], r.get("count")) for r in last["data"]["rows"]]


async def test_a_turn_ends_on_next_step_rows_and_questions(
    doubles: ExploreDoubles,
) -> None:
    command = await run_explore(
        explore_state(_BUILD_PROMPT), strategy_session=empty_strategy()
    )

    assert command.goto == "finalize_turn"
    assert "pending_approval" not in update_of(command)
    assert doubles.of_type("tool-approval-request") == []
    assert _rows(doubles) == [
        ("add_step", KEEP_ROW, None),
        ("add_step", ADD_ROW, None),
        ("ask", FOLLOW_UP_QUESTION, None),
    ]
    assert domain_of(command).follow_ups.rows[0].label == KEEP_ROW


async def test_the_card_reply_follows_the_facts(doubles: ExploreDoubles) -> None:
    await run_explore(explore_state(_BUILD_PROMPT), strategy_session=empty_strategy())

    types = doubles.types()
    assert types.index("data-facts") < types.index("text-delta")
    assert BUILT_REPLY in doubles.replies()
    assert types[0] == "data-turn-status"


async def test_a_turn_records_its_exchange(doubles: ExploreDoubles) -> None:
    del doubles
    domain = domain_of(
        await run_explore(
            explore_state(_BUILD_PROMPT), strategy_session=empty_strategy()
        )
    )

    assert domain.exchanges[-1].said == _BUILD_PROMPT
    assert domain.exchanges[-1].card == ""
    assert BUILT_REPLY in domain.exchanges[-1].reply
    assert _BUILD_PROMPT in domain.request_messages


async def test_a_turn_without_changes_offers_its_question(
    doubles: ExploreDoubles,
) -> None:
    command = await run_explore(explore_state(_ECHO_PROMPT))

    assert "pending_approval" not in update_of(command)
    assert _rows(doubles) == [("ask", FOLLOW_UP_QUESTION, None)]
    assert doubles.replies() == [SINGLE_ECHO]
    assert domain_of(command).exchanges[-1].reply == SINGLE_ECHO


async def test_a_stated_preference_parks_under_single_phase(
    doubles: ExploreDoubles,
) -> None:
    command = await run_explore(explore_state(_PREFERENCE_PROMPT))

    park = update_of(command)["pending_approval"]
    lead_wrote: list[object] = []
    ask_about_the_preferences(
        DeferredToolRequests(
            approvals=[
                ToolCallPart("remember", park.tool_args, tool_call_id=park.tool_call_id)
            ]
        ),
        lead_wrote.append,
    )
    assert (park.phase, park.tool_name) == (SINGLE_PHASE, "remember")
    assert doubles.of_type("data-tool-summary")[-1:] == chunks_of(lead_wrote)
    assert chunks_of(lead_wrote)[0]["data"]["action"].startswith(
        "Remember in your later conversations: Default organism:"
    )
    assert domain_of(command).exchanges[-1].card == "approve remember"


async def test_an_answered_preference_resumes_to_its_rows(
    doubles: ExploreDoubles,
) -> None:
    first = explore_state(_PREFERENCE_PROMPT)
    parked = await run_explore(first)
    card: PendingApproval = update_of(parked)["pending_approval"]
    answered = first.model_copy(
        update={
            "domain": domain_of(parked),
            "pending_approval": card,
            "approval_responses": {
                card.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
            },
        }
    )

    resumed = await run_explore(answered)

    assert update_of(resumed)["pending_approval"] is None
    assert [kind for kind, *_ in _rows(doubles)] == ["ask"]
    assert domain_of(resumed).exchanges[-1].kind == "card_answer"
    assert domain_of(resumed).exchanges[-1].said == "yes"
    assert doubles.replies()[-1] == REMEMBERED_REPLY


async def test_a_fresh_turn_emits_no_turn_route(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(explore_state(_ECHO_PROMPT))

    assert doubles.of_type("data-turn-route") == []


async def test_an_answered_card_emits_no_turn_route(
    doubles: ExploreDoubles,
) -> None:
    first = explore_state(_PREFERENCE_PROMPT)
    parked = await run_explore(first)
    card: PendingApproval = update_of(parked)["pending_approval"]
    answered = first.model_copy(
        update={
            "domain": domain_of(parked),
            "pending_approval": card,
            "approval_responses": {
                card.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
            },
        }
    )

    await run_explore(answered)

    assert doubles.of_type("data-turn-route") == []
