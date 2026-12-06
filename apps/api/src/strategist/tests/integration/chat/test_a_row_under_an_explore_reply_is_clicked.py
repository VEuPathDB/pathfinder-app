from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform import db
from fastapi import FastAPI
from procrastinate.testing import InMemoryConnector
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import CombineOp, StrategyAst, StrategyStepNode
from veupathdb.errors import WDKError

from strategist.domain.follow_ups import (
    BUILD_ONTO_OPENING,
    BUILD_OPENING,
    STALE,
    FollowUpRow,
    FollowUpRows,
    RowOutcome,
)
from strategist.domain.root_genes import RootGenes
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.persistence.repositories.conversation_update import ConversationUpdate
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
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
from strategist_scripted.models.explore_arc import ONTO_ARC, ONTO_LABEL
from strategist_scripted.models.played import FOLLOW_UP_QUESTION
from strategist_scripted.models.single_arcs import PICKED_REPLY
from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import GENE_TYPE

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


_HELD = ("PF3D7_0000000", "PF3D7_0000001", "PF3D7_9999999")
_ONTO_PROMPT = f"Which genes of my strategy carry a signal peptide? [[arc:{ONTO_ARC}]]"


def _coding_genes(gene_type: str = "protein coding") -> StrategyAst:
    organism = MultiPickValue(values=[SiteValues.for_site("plasmodb").organism])
    root = StrategyStepNode(
        id="coding",
        search_name=GENE_TYPE,
        parameters={
            "organism": organism,
            "geneType": MultiPickValue(values=[gene_type]),
        },
    )
    return StrategyAst(record_type="transcript", root=root)


async def _thread_holding_a_strategy(user_id: UUID) -> UUID:
    conversation_id = uuid4()
    async with db.async_session_factory() as session:
        session.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conversation_id,
                user_id=user_id,
                site_id="plasmodb",
                name="coding genes",
            )
        )
        await session.flush()
        await ConversationRepository(session).update_conversation(
            conversation_id,
            ConversationUpdate(
                strategy_ast=_coding_genes(), record_type="transcript", step_count=1
            ),
        )
        revisions = StrategyRevisionRepository(session)
        latest = await revisions.latest(conversation_id)
        assert latest is not None
        await revisions.keep_root_genes(latest.id, RootGenes(total=3, ids=_HELD))
        await session.commit()
    return conversation_id


async def _move_the_strategy(conversation_id: UUID) -> None:
    async with db.async_session_factory() as session:
        await ConversationRepository(session).update_conversation(
            conversation_id,
            ConversationUpdate(
                strategy_ast=_coding_genes("rRNA encoding"),
                record_type="transcript",
                step_count=1,
            ),
        )
        await session.commit()


def _reply(chunks: list[dict[str, Any]]) -> str:
    return "".join(str(c["delta"]) for c in chunks if c["type"] == "text-delta")


async def test_a_plan_onto_the_strategy_is_offered_and_built_onto_it(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = await _thread_holding_a_strategy(authed_user_id)
    rows = _rows(
        await run_one_chat_turn(
            app=app,
            user_id=authed_user_id,
            connector=in_memory_jobs,
            prompt=_ONTO_PROMPT,
            conversation_id=cid,
            mode="explore",
        )
    )

    chunks = await _click(app, authed_user_id, in_memory_jobs, cid, rows[0])

    state = await checkpointed(cid)
    picked = state.domain.picked_offer(state.turn_markers.picked_reading)
    assert [(r.kind, r.label, r.count, r.operator) for r in rows] == [
        ("build", f"{BUILD_ONTO_OPENING}{ONTO_LABEL}", 2, CombineOp.INTERSECT),
        ("ask", FOLLOW_UP_QUESTION, None, None),
    ]
    assert routes(chunks) == ["build"]
    assert (await turn_modes(cid))[-1] == ("assistant", "build")
    assert picked is not None
    assert picked.onto is not None
    assert picked.onto.operator == CombineOp.INTERSECT
    assert PICKED_REPLY in _reply(chunks)
    assert f"- structure: the current strategy INTERSECT {FIRST_READING}" in _reply(
        chunks
    )


async def test_a_plan_onto_a_strategy_that_moved_since_its_row_is_refused(
    app: FastAPI, authed_user_id: UUID, in_memory_jobs: InMemoryConnector
) -> None:
    cid = await _thread_holding_a_strategy(authed_user_id)
    rows = _rows(
        await run_one_chat_turn(
            app=app,
            user_id=authed_user_id,
            connector=in_memory_jobs,
            prompt=_ONTO_PROMPT,
            conversation_id=cid,
            mode="explore",
        )
    )
    await _move_the_strategy(cid)

    chunks = await _click(app, authed_user_id, in_memory_jobs, cid, rows[0])

    state = await checkpointed(cid)
    assert routes(chunks) == ["build"]
    assert (state.turn_markers.picked_reading, state.turn_markers.row_outcome) == (
        None,
        RowOutcome.refused(rows[0], STALE),
    )
    assert PICKED_REPLY not in _reply(chunks)
