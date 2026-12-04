from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.spec import turn_input
from langgraph.checkpoint.memory import InMemorySaver

from strategist.ai.explore import explore_model
from strategist.ai.graph import apply_row_node, builder, nodes, route_node
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.message_intent import flagged_intent
from strategist.ai.single import rows
from strategist.domain.follow_ups import FollowUpRow
from strategist.domain.message_reading import MessageFlags
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.live_counts import SiteRead
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    install_explore_doubles,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai._row_catalog import install_row_catalog
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    install_stub_api,
)


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    return install_stub_api(monkeypatch)


@pytest.fixture
def mock_turn(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    doubles = install_explore_doubles(monkeypatch)

    async def _flags(*_args: object) -> ReadAhead:
        return ReadAhead(
            route="build", fingerprint="", intent=flagged_intent(MessageFlags())
        )

    async def _nothing(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(explore_model, "is_mock_deployment", lambda: True)
    monkeypatch.setattr(route_node, "read_the_flags", _flags)
    monkeypatch.setattr(route_node, "charge_spend", _nothing)
    monkeypatch.setattr(route_node, "get_stream_writer", lambda: lambda _p: None)

    async def _read(**_seat: object) -> SiteRead:
        return SiteRead()

    async def _uncounted(
        _ctx: object, stated: Sequence[FollowUpRow], _graph: object
    ) -> list[int | None]:
        return [None for _ in stated]

    install_row_catalog(monkeypatch)
    monkeypatch.setattr(rows, "measured_counts", _uncounted)

    monkeypatch.setattr(nodes, "write_turn_message", _nothing)
    monkeypatch.setattr(apply_row_node, "read_the_site_into_the_thread", _read)
    return doubles


class SingleThread:
    def __init__(self, session: StrategySession) -> None:
        self.session = session
        self.conversation_id, self.user_id = uuid4(), uuid4()
        self.graph = builder.build_strategist_graph(InMemorySaver())
        self.config: Any = {"configurable": {"thread_id": str(self.conversation_id)}}
        self.context = turn_runtime(
            strategy_session=session, user_id=self.user_id, build_agent="single"
        )

    async def send(
        self, message_id: UUID | None = None, **fields: Any
    ) -> dict[str, Any]:
        update: Any = turn_input(
            PipelineState(
                conversation_id=self.conversation_id,
                user_id=self.user_id,
                site_id="plasmodb",
                mode="build",
                user_message_id=message_id or uuid4(),
                **fields,
            )
        )
        await self.graph.ainvoke(update, config=self.config, context=self.context)
        return (await self.graph.aget_state(self.config)).values


def replies(doubles: ExploreDoubles) -> str:
    return "".join(str(chunk["delta"]) for chunk in doubles.of_type("text-delta"))


def transcript(index: int) -> dict[str, Any]:
    gene = f"PF3D7_{index:07d}"
    return {
        "displayName": f"{gene}.1",
        "id": [
            {"name": "source_id", "value": f"{gene}.1"},
            {"name": "gene_source_id", "value": gene},
        ],
        "attributes": {
            "gene_product": "erythrocyte membrane protein 1",
            "organism": "Plasmodium falciparum 3D7",
        },
    }
