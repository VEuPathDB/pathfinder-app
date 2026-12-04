from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.spec import turn_input
from langgraph.checkpoint.memory import InMemorySaver
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import CombineOp

from strategist.ai.conversation._turn_helpers import (
    build_turn_start,
    clicked_row_input,
)
from strategist.ai.conversation.request_body import ChatRequestBody
from strategist.ai.graph import apply_row_node, builder
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.assistants.strategist_spec import build_strategist_spec
from strategist.domain.follow_ups import FollowUpRow, FollowUpRows, RowOutcome
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.live_counts import SiteRead
from strategist.tests._support.arrival import serve_no_last_change
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    install_stub_api,
    leaf,
    session_with,
)

MESSAGE = UUID(int=31)
_ROW = FollowUpRow(
    id="r4",
    label="Keep those in P. falciparum 3D7",
    kind="add_step",
    search_name="GenesByTaxon",
    parameters={"organism": ["Plasmodium falciparum 3D7"]},
    operator=CombineOp.INTERSECT,
)


@pytest.fixture
def visited(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    order: list[str] = []

    def _agent(**_seat: object) -> Any:
        async def _node(state: PipelineState) -> dict[str, Any]:
            order.append(f"single:{state.user_prompt}")
            return {}

        return _node

    async def _read(
        *, session: StrategySession, conversation_id: UUID, db_session_factory: Any
    ) -> SiteRead:
        del session, conversation_id, db_session_factory
        order.append("site_read")
        return SiteRead()

    serve_no_last_change(monkeypatch)
    monkeypatch.setattr(builder, "make_explore_node", _agent)
    monkeypatch.setattr(apply_row_node, "read_the_site_into_the_thread", _read)
    return order


def _body(conversation_id: UUID) -> ChatRequestBody:
    return ChatRequestBody.model_validate(
        {
            "conversationId": str(conversation_id),
            "siteId": "plasmodb",
            "mode": "build",
            "rowId": _ROW.id,
            "messages": [
                {
                    "id": str(MESSAGE),
                    "role": "user",
                    "parts": [{"type": "text", "text": _ROW.label}],
                }
            ],
        }
    )


async def test_a_click_is_applied_before_the_agent_and_checkpointed(
    visited: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_api: StubAPI = install_stub_api(monkeypatch)
    stub_api.wdk.answer_size = 410
    session = session_with(
        leaf(
            "a",
            params={"organism": MultiPickValue(values=["Plasmodium falciparum 3D7"])},
        ),
        {"a": 100},
    )
    conversation_id = uuid4()
    body = _body(conversation_id)
    start = build_turn_start(
        body, uuid4(), turn_message_id=uuid4(), turn_start_event_id=0
    )
    graph = builder.build_strategist_graph(InMemorySaver())
    config: Any = {"configurable": {"thread_id": str(conversation_id)}}
    before = PipelineState(
        conversation_id=conversation_id,
        user_id=start.user_id,
        site_id="plasmodb",
        mode="build",
        domain=StrategyDomainState(follow_ups=FollowUpRows().replaced_by([_ROW])),
    )
    await graph.aupdate_state(config, turn_input(before), as_node="finalize_turn")

    graph_input: Any = {
        **turn_input(build_strategist_spec().build_initial_state(start)),
        **clicked_row_input(body, start),
    }
    await graph.ainvoke(
        graph_input,
        config=config,
        context=turn_runtime(strategy_session=session),
    )

    values = (await graph.aget_state(config)).values
    domain = values["domain"]
    assert visited == ["site_read", f"single:{_ROW.label}"]
    assert (values["clicked_row"], domain.follow_ups.rows) == (None, ())
    assert domain.markers_for(MESSAGE).row_outcome == RowOutcome(
        applied=True, row=_ROW, count=410
    )
