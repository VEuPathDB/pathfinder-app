from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector

from strategist.tests.integration.chat._helpers import (
    decline_card,
    post_chat_turn,
    run_one_chat_turn,
    work_line_parts,
    work_lines,
)

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)

_REMEMBER_PROMPT = "Remember that I work with P. falciparum 3D7. [[arc:remember]]"


def _call_id(chunks: list[dict[str, object]]) -> str:
    [asked] = [c for c in chunks if c["type"] == "tool-approval-request"]
    return str(asked["toolCallId"])


async def test_a_card_waiting_on_the_researcher_says_what_it_waits_on(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    asked = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=_REMEMBER_PROMPT,
        mode="build",
    )

    assert work_lines(asked) == [
        (
            "Waiting for your answer before keeping a note",
            None,
            "waiting",
            [_call_id(asked)],
        )
    ]


_DECLINED = ("Keep a note", "Declined", "declined")


async def test_a_declined_card_reads_as_declined_in_the_resumed_turn(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    asked = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=_REMEMBER_PROMPT,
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
    assert work_line_parts([*asked, *resumed]) == [
        (group, [("Keeping a note", None, "running")]),
        (
            group,
            [("Waiting for your answer before keeping a note", None, "waiting")],
        ),
        (group, [("Keeping a note", None, "running")]),
        (group, [("Keep a note", "Declined", "declined")]),
        (group, [_DECLINED, ("Checking the strategy", None, "running")]),
        (group, [_DECLINED, ("Checked the strategy", None, "ok")]),
        (
            group,
            [
                _DECLINED,
                (
                    "Checked the strategy against the request",
                    "No strategy to check",
                    "empty",
                ),
            ],
        ),
    ]
