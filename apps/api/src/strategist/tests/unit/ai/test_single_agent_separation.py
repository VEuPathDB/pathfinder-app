from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from pydantic_ai import ApprovalRequired
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.ai.graph._explore_turn import record_explore_turn
from strategist.ai.single import adoption, restores
from strategist.ai.tools.standalone import strategy
from strategist.domain.strategy.build_outcome import BuildOutcome
from strategist.domain.strategy.minted_spec import minted_root
from strategist.domain.strategy.session import StrategySession
from strategist.domain.strategy.step_words import StepWords
from strategist.services.control_sets import ControlSetResponse, NewControlSet
from strategist.tests._support.database import detached_session
from strategist.tests._support.separation import (
    SIGNAL_PEPTIDE,
    TASK_ID,
    answered_by_a_separation,
    recorded_offer,
    recorded_separation,
)
from strategist.tests.unit.ai._single_turns import (
    REPLACE_QUESTION,
    Asked,
    approved,
    asked,
    empty_strategy,
    held_strategy,
    single_context,
)
from strategist.tests.unit.ai.tools.conftest import summary_of

__all__ = ["asked"]

_CONTROL_SET_ID = "5f1c6a2e-0000-4000-8000-00000000c0de"


class _Writes:
    def __init__(self) -> None:
        self.pushed: list[StrategyStepNode] = []
        self.words: list[StepWords] = []
        self.saved: list[NewControlSet] = []


@pytest.fixture
def writes(monkeypatch: pytest.MonkeyPatch) -> _Writes:
    seen = _Writes()

    async def _built(**kwargs: Any) -> BuildOutcome:
        seen.pushed.append(kwargs["root"])
        seen.words.append(kwargs["deps"].step_words)
        return BuildOutcome(pushed_step_ids=[kwargs["root"].id])

    async def _created(
        session: AsyncSession,
        spec: NewControlSet,
        *,
        user_id: UUID,
        conversation_id: UUID | None,
    ) -> ControlSetResponse:
        del session, conversation_id
        seen.saved.append(spec)
        return ControlSetResponse(
            id=_CONTROL_SET_ID,
            name=spec.name,
            site_id=spec.site_id,
            record_type=spec.record_type,
            positive_ids=spec.positive_ids,
            negative_ids=spec.negative_ids,
            source=spec.source,
            tags=[],
            version=1,
            is_public=False,
            user_id=str(user_id),
            created_at="2026-09-24T00:00:00Z",
        )

    monkeypatch.setattr(strategy, "build_the_tree", _built)
    monkeypatch.setattr(adoption, "create_control_set", _created)
    return seen


def _offered(session: StrategySession) -> Any:
    ctx = single_context(session, db_session_factory=detached_session)
    offer = recorded_offer()
    ctx.deps.state.domain.separation_offers[offer.task_id] = offer
    return ctx


def test_a_resumed_separation_keeps_its_offer_on_the_thread() -> None:
    state = answered_by_a_separation(recorded_separation(SIGNAL_PEPTIDE)).state

    record_explore_turn(state)

    assert list(state.domain.separation_offers) == [str(TASK_ID)]


async def test_an_adopted_offer_builds_the_measured_tree_and_attaches_the_controls(
    writes: _Writes,
) -> None:
    ctx = _offered(empty_strategy())
    minted = minted_root(recorded_offer().spec)
    assert minted is not None

    adopted = await restores.adopt_separating_strategy(ctx, str(TASK_ID))

    said = summary_of(adopted).data
    assert (said["action"], said["result"]) == (
        "Built the offered strategy: Test",
        "0 steps, count not available",
    )
    [pushed] = writes.pushed
    domain = ctx.deps.state.domain
    assert sorted(
        s.search_name for s in flatten_tree(pushed).values() if s.search_name
    ) == sorted(s.search_name for s in flatten_tree(minted).values() if s.search_name)
    assert [s.source for s in writes.saved] == ["separation"]
    assert [held.id for held in domain.control_sets] == [_CONTROL_SET_ID]


async def test_an_adopted_offer_states_why_each_step_runs(writes: _Writes) -> None:
    offer = recorded_offer()

    await restores.adopt_separating_strategy(_offered(empty_strategy()), str(TASK_ID))

    [words] = writes.words
    assert (words.criterion_texts, words.rationales) == (
        {c.id: c.text for c in offer.spec.criteria},
        {c.id: c.rationale for c in offer.spec.criteria},
    )


async def test_an_offer_over_a_strategy_asks_first(
    writes: _Writes, asked: Asked
) -> None:
    ctx = _offered(held_strategy())

    with pytest.raises(ApprovalRequired):
        await restores.adopt_separating_strategy(ctx, str(TASK_ID))

    assert (asked.summaries(), writes.pushed) == ([REPLACE_QUESTION], [])


async def test_an_approved_offer_over_a_strategy_is_built(
    writes: _Writes, asked: Asked
) -> None:
    ctx = _offered(held_strategy())
    with pytest.raises(ApprovalRequired):
        await restores.adopt_separating_strategy(ctx, str(TASK_ID))

    await restores.adopt_separating_strategy(approved(ctx), str(TASK_ID))

    assert (len(writes.pushed), asked.summaries()) == (1, [REPLACE_QUESTION])
