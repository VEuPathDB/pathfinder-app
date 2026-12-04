from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

import pytest
from assistant_core.spec import turn_input
from langgraph.checkpoint.memory import InMemorySaver
from pydantic_ai.ui.vercel_ai.request_types import ToolApprovalResponded
from veupathdb.wdk import WDKStepTree

from strategist.ai.explore import explore_model
from strategist.ai.graph import apply_row_node, builder, nodes, route_node
from strategist.ai.graph.read_ahead import ReadAhead
from strategist.ai.graph.state import PipelineState
from strategist.ai.lead.message_intent import flagged_intent
from strategist.ai.single import rows
from strategist.domain.follow_ups import ClickedRow, FollowUpRow
from strategist.domain.gene_preview import GENE_PREVIEW_PART, PREVIEW_ROWS
from strategist.domain.message_reading import MessageFlags
from strategist.domain.modes import SINGLE_PHASE
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.live_counts import SiteRead
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    install_explore_doubles,
)
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai._row_catalog import install_row_catalog
from strategist.tests.unit.ai._single_turns import (
    REPLACE_QUESTION,
    Asked,
    asked,
    empty_strategy,
    held_strategy,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    install_stub_api,
)
from strategist_scripted.models.single_arcs import (
    BUILT_REPLY,
    KEEP_ROW,
    REPLACED_REPLY,
    ROW_REPLY,
    ROWS,
    SINGLE_BUILD_ARC,
    SINGLE_ECHO,
    SINGLE_REPLACE_ARC,
    SINGLE_ROW_ARC,
)

__all__ = ["asked"]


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


class _Thread:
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


def _replies(doubles: ExploreDoubles) -> str:
    return "".join(str(chunk["delta"]) for chunk in doubles.of_type("text-delta"))


@pytest.mark.usefixtures("mock_turn")
async def test_a_mock_build_turn_builds_and_offers_its_rows(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    thread = _Thread(empty_strategy())

    values = await thread.send(
        user_prompt=f"Protein-coding genes [[arc:{SINGLE_BUILD_ARC}]]"
    )

    rows = values["domain"].follow_ups.rows
    assert (stub_api.created_searches(), [r.label for r in rows]) == (
        ["GenesByTaxon"],
        list(ROWS),
    )
    assert BUILT_REPLY in _replies(mock_turn)


def _transcript(index: int) -> dict[str, Any]:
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


@pytest.mark.usefixtures("mock_turn")
async def test_a_turn_that_builds_previews_the_first_ten_genes_once(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    stub_api.wdk.records = [_transcript(i) for i in range(12)]
    session = empty_strategy()

    await _Thread(session).send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")

    sync = session.sync_state
    assert sync is not None
    [preview] = mock_turn.of_type(GENE_PREVIEW_PART)
    genes = preview["data"]["genes"]
    assert (len(genes), genes[0]["recordId"], preview["data"]["url"]) == (
        PREVIEW_ROWS,
        "PF3D7_0000000",
        (
            "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/"
            f"{sync.wdk_strategy_id}/{sync.wdk_root_step_id}/summary:_default"
        ),
    )


@pytest.mark.usefixtures("mock_turn")
async def test_a_turn_that_changes_nothing_shows_no_preview(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    stub_api.wdk.records = [_transcript(i) for i in range(12)]
    session = held_strategy()
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=300)

    await _Thread(session).send(user_prompt=f"Go on [[arc:{SINGLE_ROW_ARC}]]")

    assert mock_turn.of_type(GENE_PREVIEW_PART) == []


@pytest.mark.usefixtures("mock_turn")
async def test_a_mock_row_turn_offers_new_rows(mock_turn: ExploreDoubles) -> None:
    thread = _Thread(held_strategy())

    values = await thread.send(user_prompt=f"Keep going [[arc:{SINGLE_ROW_ARC}]]")

    assert [r.label for r in values["domain"].follow_ups.rows] == list(ROWS)
    assert ROW_REPLY in _replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_mock_build_over_a_strategy_asks_and_replaces_on_a_yes(
    mock_turn: ExploreDoubles, stub_api: StubAPI, asked: Asked
) -> None:
    session = held_strategy()
    thread = _Thread(session)

    parked = await thread.send(user_prompt=f"Start over [[arc:{SINGLE_REPLACE_ARC}]]")
    card = parked["pending_approval"]
    await thread.send(
        approval_responses={
            card.tool_call_id: ToolApprovalResponded(id="a-1", approved=True)
        }
    )

    graph = session.graph
    assert graph is not None
    assert (card.phase, asked.summaries(), stub_api.created_searches()) == (
        SINGLE_PHASE,
        [REPLACE_QUESTION],
        ["GenesByTaxon"],
    )
    assert {"a", "b", "c"} & set(graph.steps) == set()
    assert REPLACED_REPLY in _replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_clicked_row_is_applied_before_the_mock_agent_answers(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    session = empty_strategy()
    thread = _Thread(session)
    built = await thread.send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")
    row = built["domain"].follow_ups.rows[0]
    message_id = uuid4()

    clicked = await thread.send(
        message_id=message_id,
        user_prompt=KEEP_ROW,
        clicked_row=ClickedRow(row_id=row.id, message_id=message_id),
    )

    outcome = clicked["domain"].markers_for(message_id).row_outcome
    graph = session.graph
    assert graph is not None
    assert (row.label, outcome.applied, outcome.row.id) == (KEEP_ROW, True, row.id)
    assert (stub_api.created_searches(), len(graph.steps)) == (
        ["GenesByTaxon", "GenesByTaxon"],
        3,
    )
    assert SINGLE_ECHO in _replies(mock_turn)


@pytest.mark.usefixtures("mock_turn")
async def test_a_clicked_row_previews_the_result_it_made(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    thread = _Thread(empty_strategy())
    built = await thread.send(user_prompt=f"Every gene [[arc:{SINGLE_BUILD_ARC}]]")
    stub_api.wdk.records = [_transcript(i) for i in range(3)]
    message_id = uuid4()

    await thread.send(
        message_id=message_id,
        user_prompt=KEEP_ROW,
        clicked_row=ClickedRow(
            row_id=built["domain"].follow_ups.rows[0].id, message_id=message_id
        ),
    )

    [_, clicked] = mock_turn.of_type(GENE_PREVIEW_PART)
    assert [g["recordId"] for g in clicked["data"]["genes"]] == [
        "PF3D7_0000000",
        "PF3D7_0000001",
        "PF3D7_0000002",
    ]
