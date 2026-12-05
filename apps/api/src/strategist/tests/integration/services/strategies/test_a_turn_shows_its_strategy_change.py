from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from assistant_core.platform import db
from veupathdb.auth_context import veupathdb_auth_token_ctx
from veupathdb.domain.parameters import (
    PHYLETIC_EXPRESSION_PARAM,
    PHYLETIC_EXPRESSION_SEARCH,
    StringValue,
)
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.assistants.strategist_spec import strategy_change_chunks
from strategist.domain.strategy.ast_diff import StepMark
from strategist.domain.strategy_change import ChangeKind, HeadlineClause
from strategist.domain.turn_writes import TurnWrites
from strategist.persistence.models import User
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.persistence.repositories.conversation_update import ConversationUpdate
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.conversations.turns import writes_named_by
from strategist.services.strategies.turn_change import turn_strategy_change
from strategist.tests.integration.persistence._strategy_shapes import (
    leaf,
    three_step_ast,
)


@pytest.fixture
def signed_in(require_wdk_creds: str) -> Iterator[None]:
    handle = veupathdb_auth_token_ctx.set(require_wdk_creds)
    yield
    veupathdb_auth_token_ctx.reset(handle)


async def _seed_thread(site_id: str = "plasmodb") -> UUID:
    user_id, conversation_id = uuid4(), uuid4()
    async with db.async_session_factory() as session:
        session.add(User(id=user_id))
        await session.flush()
        session.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conversation_id,
                user_id=user_id,
                site_id=site_id,
                name="change line",
            ),
        )
        await session.commit()
    return conversation_id


def _protease_alone() -> StrategyAst:
    return StrategyAst(
        record_type="transcript",
        root=leaf("protease", "protease"),
        step_counts={"protease": 479},
    )


def _joined(gametocyte: str) -> StrategyAst:
    ast = three_step_ast()
    gameto = ast.root.secondary_input
    assert gameto is not None
    parameters = {**gameto.parameters}
    parameters["text_expression"] = leaf("x", gametocyte).parameters["text_expression"]
    return ast.model_copy(
        update={
            "root": ast.root.model_copy(
                update={
                    "secondary_input": gameto.model_copy(
                        update={"parameters": parameters}
                    )
                }
            ),
            "step_counts": {"protease": 479, "gameto": 1206, "combine": 61},
        }
    )


async def _turn(conversation_id: UUID, *writes: StrategyAst) -> UUID:
    message_id = uuid4()
    with writes_named_by(
        TurnWrites(conversation_id=conversation_id, message_id=message_id)
    ):
        for ast in writes:
            async with db.async_session_factory() as session:
                await ConversationRepository(session).update_conversation(
                    conversation_id,
                    ConversationUpdate(
                        strategy_ast=ast,
                        record_type="transcript",
                        step_count=len(ast.root.input_ids()) + 1,
                    ),
                )
                await session.commit()
    return message_id


@pytest.mark.live_wdk
async def test_each_turn_shows_the_change_from_the_turn_before(
    patch_app_db_engine: None, db_cleaner: None, signed_in: None
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in
    conversation_id = await _seed_thread()
    first = await _turn(conversation_id, _protease_alone())
    second = await _turn(conversation_id, _joined("gametocyte"), _joined("gamete"))

    async with db.async_session_factory() as session:
        started = await turn_strategy_change(
            session, conversation_id=conversation_id, message_id=first
        )
        added = await turn_strategy_change(
            session, conversation_id=conversation_id, message_id=second
        )
        newest = await StrategyRevisionRepository(session).latest(conversation_id)

    assert started is not None
    assert added is not None
    assert newest is not None
    assert started.headline == (
        HeadlineClause(kind=ChangeKind.ADDED, verb="Started with", rest="GenesByText"),
    )
    assert (started.count_before, started.count_after) == (None, 479)
    assert [(row.kind, row.step) for row in added.rows] == [
        (ChangeKind.ADDED, "GenesByText")
    ]
    shown = {move.after: move.name for move in added.rows[0].settings}
    assert shown["gamete"] not in {"", "text_expression"}
    assert (added.count_before, added.count_after) == (479, 61)
    assert added.revision_id == newest.id
    assert {step.id: step.mark for step in added.steps} == {
        "protease": StepMark.KEPT,
        "gameto": StepMark.ADDED,
        "combine": StepMark.ADDED,
    }
    assert {step.id: step.estimated_size for step in added.steps} == {
        "protease": 479,
        "gameto": 1206,
        "combine": 61,
    }


async def test_a_turn_that_wrote_nothing_shows_no_change(
    patch_app_db_engine: None, db_cleaner: None
) -> None:
    del patch_app_db_engine, db_cleaner
    conversation_id = await _seed_thread()
    await _turn(conversation_id, _protease_alone())
    quiet = await _turn(conversation_id)

    async with db.async_session_factory() as session:
        change = await turn_strategy_change(
            session, conversation_id=conversation_id, message_id=quiet
        )

    assert [change] == [None]


@pytest.mark.live_wdk
async def test_the_turn_ends_on_its_change_part(
    patch_app_db_engine: None, db_cleaner: None, signed_in: None
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in
    conversation_id = await _seed_thread()
    await _turn(conversation_id, _protease_alone())
    second = await _turn(conversation_id, _joined("gametocyte"))

    chunks = await strategy_change_chunks(conversation_id, message_id=second)

    assert [chunk["type"] for chunk in chunks] == ["data-strategy-change"]
    data = chunks[0]["data"]
    assert [(row["verb"], row["step"]) for row in data["rows"]] == [
        ("Added", "GenesByText")
    ]
    assert (data["countBefore"], data["countAfter"]) == (479, 61)


async def test_the_change_part_names_the_message_the_epilogue_passes(
    patch_app_db_engine: None, db_cleaner: None
) -> None:
    del patch_app_db_engine, db_cleaner
    conversation_id = await _seed_thread()
    await _turn(conversation_id, _joined("gametocyte"))
    second = await _turn(conversation_id, _protease_alone())

    chunks = await strategy_change_chunks(conversation_id, message_id=second)
    unwritten = await strategy_change_chunks(conversation_id, message_id=uuid4())

    assert [(row["verb"], row["step"]) for row in chunks[0]["data"]["rows"]] == [
        ("Removed", "GenesByText")
    ]
    assert unwritten == ()


def _pattern(expression: str) -> StrategyAst:
    return StrategyAst(
        record_type="group",
        root=StrategyStepNode(
            id="pattern",
            search_name=PHYLETIC_EXPRESSION_SEARCH,
            parameters={PHYLETIC_EXPRESSION_PARAM: StringValue(value=expression)},
        ),
        step_counts={"pattern": 1},
    )


@pytest.mark.live_wdk
async def test_a_changed_phyletic_expression_reads_in_taxon_names(
    patch_app_db_engine: None, db_cleaner: None, signed_in: None
) -> None:
    del patch_app_db_engine, db_cleaner, signed_in
    conversation_id = await _seed_thread("orthomcl")
    await _turn(conversation_id, _pattern("pfal>=1T AND tgon=0T"))
    second = await _turn(conversation_id, _pattern("pfal+pviv>=2T AND tgon=0T"))

    async with db.async_session_factory() as session:
        change = await turn_strategy_change(
            session, conversation_id=conversation_id, message_id=second
        )

    assert change is not None
    assert [(move.before, move.after) for move in change.rows[0].settings] == [
        (
            (
                "at least 1 genome of Plasmodium falciparum 3D7 and no genome of "
                "Toxoplasma gondii ME49"
            ),
            (
                "all 2 genomes of these 2: Plasmodium falciparum 3D7, Plasmodium "
                "vivax Sal-1 and no genome of Toxoplasma gondii ME49"
            ),
        )
    ]
