from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector
from veupathdb.errors import WDKError

from strategist.domain.follow_ups import BUILD_OPENING, FollowUpRow, FollowUpRows
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    FIRST_READING,
    GENE_TYPE_REPORT,
    NO_READING_PROMPT,
    SECOND_READING,
    SIGNAL_PEPTIDE_REPORT,
    serve_recorded_readings,
)
from strategist.tests._support.recorded_counts import recorded_count
from strategist.tests._support.recorded_searches import (
    serve_recorded_plasmodb,
    suite_search,
)
from strategist.tests.integration.chat._helpers import (
    chat_post_body,
    checkpointed,
    post_chat_turn,
    routes,
    run_one_chat_turn,
    turn_modes,
    types,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api
from strategist_scripted.models.played import FOLLOW_UP_QUESTION

pytestmark = pytest.mark.usefixtures(
    "patch_app_db_engine", "db_cleaner", "signed_in_to_veupathdb", "app_memory_store"
)


@pytest.fixture(autouse=True)
def recorded_plasmodb(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_recorded_readings(monkeypatch)
    serve_recorded_plasmodb(
        monkeypatch,
        [
            suite_search("search_genes_with_signal_peptide"),
            suite_search("search_genes_by_gene_type"),
        ],
    )
    install_stub_api(monkeypatch).refuse = WDKError("Service Unavailable", 503)


def _rows(chunks: list[dict[str, Any]]) -> tuple[FollowUpRow, ...]:
    [part] = [c for c in chunks if c["type"] == "data-follow-ups"]
    return FollowUpRows.model_validate(part["data"]).rows


async def _explored(
    app: FastAPI, user_id: UUID, connector: InMemoryConnector, cid: UUID
) -> tuple[FollowUpRow, ...]:
    chunks = await run_one_chat_turn(
        app=app,
        user_id=user_id,
        connector=connector,
        prompt=EXPLORE_PROMPT,
        conversation_id=cid,
        mode="explore",
    )
    return _rows(chunks)


async def _click(
    app: FastAPI,
    user_id: UUID,
    connector: InMemoryConnector,
    cid: UUID,
    row: FollowUpRow,
) -> list[dict[str, Any]]:
    body = {**chat_post_body(cid, row.label, mode="build"), "rowId": row.id}
    return await post_chat_turn(
        app=app, user_id=user_id, connector=connector, body=body
    )


async def test_an_explore_reply_ends_on_a_build_row_per_reading_then_its_questions(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    rows = await _explored(app, authed_user_id, in_memory_jobs, uuid4())

    assert [(r.kind, r.label, r.count) for r in rows] == [
        (
            "build",
            f"{BUILD_OPENING}{FIRST_READING}",
            recorded_count(SIGNAL_PEPTIDE_REPORT),
        ),
        ("build", f"{BUILD_OPENING}{SECOND_READING}", recorded_count(GENE_TYPE_REPORT)),
        ("ask", FOLLOW_UP_QUESTION, None),
    ]


async def test_a_clicked_build_row_is_built_in_build_mode(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    rows = await _explored(app, authed_user_id, in_memory_jobs, cid)

    chunks = await _click(app, authed_user_id, in_memory_jobs, cid, rows[1])

    state = await checkpointed(cid)
    assert routes(chunks) == ["build"]
    assert (await turn_modes(cid))[-1] == ("assistant", "build")
    assert (
        state.domain.picked_offer(state.turn_markers.picked_reading)
        == (state.domain.offered_readings[SECOND_READING])
    )


async def test_a_clicked_question_row_is_answered_by_explore(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = uuid4()
    rows = await _explored(app, authed_user_id, in_memory_jobs, cid)

    chunks = await _click(app, authed_user_id, in_memory_jobs, cid, rows[2])

    assert routes(chunks) == ["explore"]


async def test_a_reply_with_no_buildable_reading_offers_only_its_question(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    chunks = await run_one_chat_turn(
        app=app,
        user_id=authed_user_id,
        connector=in_memory_jobs,
        prompt=NO_READING_PROMPT,
        mode="explore",
    )
    assert [(row.kind, row.label) for row in _rows(chunks)] == [
        ("ask", FOLLOW_UP_QUESTION)
    ]
    assert "text-delta" in types(chunks)
