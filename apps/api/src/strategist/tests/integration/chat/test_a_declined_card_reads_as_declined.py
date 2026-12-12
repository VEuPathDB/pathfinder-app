from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.domain.parameters import SinglePickValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.persistence.models import ConversationStrategy
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.tests._support.explore_turns import serve_recorded_readings
from strategist.tests.integration.chat._helpers import (
    decline_card,
    post_chat_turn,
    run_one_chat_turn,
    work_line_parts,
    work_lines,
)
from strategist_scripted.models.single_arcs import SINGLE_REPLACE_ARC

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)

_REPLACE_PROMPT = f"Replace the strategy. [[arc:{SINGLE_REPLACE_ARC}]]"


@pytest.fixture(autouse=True)
def _recorded_readings(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_recorded_readings(monkeypatch)


async def _seed_strategy(
    session_maker: async_sessionmaker[AsyncSession], user_id: UUID
) -> UUID:
    root = StrategyStepNode(
        id="root",
        search_name="GenesByTaxon",
        display_name="Taxon",
        parameters={"organism": SinglePickValue(value="Plasmodium falciparum 3D7")},
    )
    ast = StrategyAst(record_type="transcript", root=root)
    cid = uuid4()
    async with session_maker() as session:
        session.add(
            Conversation(
                id=cid,
                assistant_id=STRATEGIST_ASSISTANT_ID,
                user_id=user_id,
                site_id="plasmodb",
                name="Seeded strategy",
            )
        )
        await session.flush()
        session.add(
            ConversationStrategy(
                conversation_id=cid,
                strategy_ast=ast.model_dump(
                    by_alias=True, exclude_none=True, mode="json"
                ),
            )
        )
        await session.commit()
    return cid


def _call_id(chunks: list[dict[str, object]]) -> str:
    [asked] = [c for c in chunks if c["type"] == "tool-approval-request"]
    return str(asked["toolCallId"])


async def test_a_card_waiting_on_the_researcher_says_what_it_waits_on(
    app: FastAPI,
    authed_user_id: UUID,
    session_maker: async_sessionmaker[AsyncSession],
    in_memory_jobs: InMemoryConnector,
) -> None:
    cid = await _seed_strategy(session_maker, authed_user_id)
    asked = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=_REPLACE_PROMPT,
        conversation_id=cid,
        mode="build",
    )

    assert work_lines(asked) == [
        (
            "Waiting for your answer before building the strategy",
            None,
            "waiting",
            [_call_id(asked)],
        )
    ]


_DECLINED = ("Build the strategy", "Declined", "declined")


async def test_a_declined_card_reads_as_declined_in_the_resumed_turn(
    app: FastAPI,
    authed_user_id: UUID,
    session_maker: async_sessionmaker[AsyncSession],
    in_memory_jobs: InMemoryConnector,
) -> None:
    cid = await _seed_strategy(session_maker, authed_user_id)
    asked = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=_REPLACE_PROMPT,
        conversation_id=cid,
        mode="build",
    )

    resumed = await post_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        body=decline_card(cid, asked, mode="build"),
    )

    group = f"work-lines-{_call_id(asked)}"
    parts = work_line_parts([*asked, *resumed])
    assert parts[:4] == [
        (group, [("Building the strategy", None, "running")]),
        (
            group,
            [("Waiting for your answer before building the strategy", None, "waiting")],
        ),
        (group, [("Building the strategy", None, "running")]),
        (group, [_DECLINED]),
    ]
    assert parts[-1][0] == group
    assert parts[-1][1][0] == _DECLINED
    assert parts[-1][1][1][0] == "Checked the strategy against the request"
