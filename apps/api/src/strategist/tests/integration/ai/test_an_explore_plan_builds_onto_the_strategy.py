from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.persistence.models import Conversation
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from veupathdb.domain.strategy import CombineOp

from strategist.ai.explore.explore_tools import ProposedCount, propose_readings
from strategist.domain.root_genes import RootGenes
from strategist.domain.strategy.session import StrategySession
from strategist.persistence.models import User
from strategist.persistence.repositories.conversation import ConversationRepository
from strategist.persistence.repositories.conversation_update import ConversationUpdate
from strategist.persistence.repositories.strategy_revision import (
    StrategyRevisionRepository,
)
from strategist.platform.identity import STRATEGIST_ASSISTANT_ID
from strategist.services.experiment.reading_count import ProposedReadingDraft
from strategist.tests._support.explore_turns import SITE, serve_recorded_readings
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools._strategy_edit_stubs import leaf, session_with
from strategist_scripted.models.arc_args import SIGNALP_VERSIONS
from strategist_scripted.models.site_values import SiteValues
from strategist_scripted.models.strategy_specs import SIGNAL_PEPTIDE

pytestmark = pytest.mark.usefixtures("db_cleaner")

_HELD = ("PF3D7_0000000", "PF3D7_0000001", "PF3D7_9999999")
_PROPOSED: TypeAdapter[list[ProposedCount]] = TypeAdapter(list[ProposedCount])
_PEPTIDE: dict[str, Any] = {
    "label": "peptide",
    "searchName": SIGNAL_PEPTIDE,
    "parameters": {
        "organism": [SiteValues.for_site(SITE).organism],
        "signalp_version": SIGNALP_VERSIONS[0],
    },
}


def _onto(operator: str) -> ProposedReadingDraft:
    return ProposedReadingDraft.model_validate(
        {
            "title": "Signal peptides of the strategy",
            "searches": [_PEPTIDE],
            "ontoStrategy": operator,
        }
    )


async def _thread_holding(
    maker: async_sessionmaker[AsyncSession], session: StrategySession
) -> UUID:
    user_id, conversation_id = uuid4(), uuid4()
    graph = session.get_graph(None)
    assert graph is not None
    async with maker() as db:
        db.add(User(id=user_id))
        await db.flush()
        db.add(
            Conversation(
                assistant_id=STRATEGIST_ASSISTANT_ID,
                id=conversation_id,
                user_id=user_id,
                site_id=SITE,
                name="onto the strategy",
            )
        )
        await db.flush()
        await ConversationRepository(db).update_conversation(
            conversation_id,
            ConversationUpdate(
                strategy_ast=graph.to_strategy_ast(),
                record_type="transcript",
                step_count=1,
            ),
        )
        revisions = StrategyRevisionRepository(db)
        latest = await revisions.latest(conversation_id)
        assert latest is not None
        await revisions.keep_root_genes(latest.id, RootGenes(total=3, ids=_HELD))
        await db.commit()
    return conversation_id


async def test_a_plan_onto_the_strategy_counts_from_the_genes_the_thread_holds(
    monkeypatch: pytest.MonkeyPatch, session_maker: async_sessionmaker[AsyncSession]
) -> None:
    served = serve_recorded_readings(monkeypatch)
    session = session_with(leaf("taxon"), {"taxon": 100})
    ctx = lead_run_context(
        site_id=SITE,
        conversation_id=await _thread_holding(session_maker, session),
        strategy_session=session,
        db_session_factory=session_maker,
    )

    result = await propose_readings(ctx, [_onto("INTERSECT")])

    [proposed] = _PROPOSED.validate_python(result.return_value)
    offered = ctx.deps.state.domain.offered_readings[proposed.label]
    assert (proposed.gene_count, proposed.not_counted) == (2, "")
    assert offered.onto is not None
    assert offered.onto.operator == CombineOp.INTERSECT
    assert [name for name, _ in served.ran] == [SIGNAL_PEPTIDE]


async def test_a_plan_onto_a_strategy_moved_since_its_record_is_not_counted(
    monkeypatch: pytest.MonkeyPatch, session_maker: async_sessionmaker[AsyncSession]
) -> None:
    served = serve_recorded_readings(monkeypatch)
    recorded = session_with(leaf("taxon"), {"taxon": 100})
    moved = session_with(leaf("other", search_name="GenesByText"), {"other": 101})
    ctx = lead_run_context(
        site_id=SITE,
        conversation_id=await _thread_holding(session_maker, recorded),
        strategy_session=moved,
        db_session_factory=session_maker,
    )

    result = await propose_readings(ctx, [_onto("UNION")])

    [proposed] = _PROPOSED.validate_python(result.return_value)
    assert (proposed.gene_count, proposed.not_counted) == (
        None,
        (
            "The current strategy's genes were not read: the thread holds no "
            "record of its current revision."
        ),
    )
    assert served.ran == []
