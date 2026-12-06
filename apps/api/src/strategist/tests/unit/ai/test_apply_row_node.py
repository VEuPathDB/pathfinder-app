from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from langgraph.runtime import Runtime
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import CombineOp, StepKind, StrategyStep

from strategist.ai.graph import apply_row_node
from strategist.ai.graph.apply_row_node import apply_row_node as apply_row
from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.domain.follow_ups import (
    BUILD_ONTO_OPENING,
    BUILD_OPENING,
    FINISH_LABEL,
    SITE_NOT_READ,
    STALE,
    ClickedRow,
    FollowUpRow,
    FollowUpRows,
    RowOutcome,
)
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.domain.unread import Unread
from strategist.services.strategies.live_counts import SiteRead
from strategist.tests._support.arrival import serve_no_last_change
from strategist.tests._support.explore_turns import chunks_of, update_of
from strategist.tests._support.run_context import turn_runtime
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    combine,
    install_stub_api,
    leaf,
    session_with,
)

MESSAGE = UUID(int=7)
_PF = {"organism": MultiPickValue(values=["Plasmodium falciparum 3D7"])}
_PV = {"organism": MultiPickValue(values=["Plasmodium vivax P01"])}


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    return install_stub_api(monkeypatch)


@pytest.fixture
def site_reads(monkeypatch: pytest.MonkeyPatch) -> list[UUID]:
    reads: list[UUID] = []

    async def _read(
        *, session: StrategySession, conversation_id: UUID, db_session_factory: Any
    ) -> SiteRead:
        del session, db_session_factory
        reads.append(conversation_id)
        return SiteRead()

    monkeypatch.setattr(apply_row_node, "read_the_site_into_the_thread", _read)
    return reads


@pytest.fixture(autouse=True)
def _no_last_change(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_no_last_change(monkeypatch)


@pytest.fixture(autouse=True)
def written(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    payloads: list[object] = []
    monkeypatch.setattr(apply_row_node, "get_stream_writer", lambda: payloads.append)
    return payloads


def _state(row: FollowUpRow, *, clicked: str | None = None) -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id="plasmodb",
        mode="build",
        user_message_id=MESSAGE,
        user_prompt=row.label,
        clicked_row=ClickedRow(row_id=clicked or row.id, message_id=MESSAGE),
        domain=StrategyDomainState(follow_ups=FollowUpRows().replaced_by([row])),
    )


def _runtime(session: StrategySession) -> Runtime[Context]:
    return Runtime(context=turn_runtime(strategy_session=session))


def _change_organism(revision: str, row_id: str = "r1") -> FollowUpRow:
    return FollowUpRow(
        id=row_id,
        label="Set Organism to Plasmodium vivax P01 in GenesByTaxon",
        kind="change_value",
        target_step_id="a",
        action_words="Set Organism to Plasmodium vivax P01 in GenesByTaxon",
        parameters={"organism": ["Plasmodium vivax P01"]},
        target_revision=revision,
    )


def _domain(update: dict[str, Any]) -> StrategyDomainState:
    domain = update["domain"]
    assert isinstance(domain, StrategyDomainState)
    return domain


def _outcome(update: dict[str, Any]) -> RowOutcome | None:
    return _domain(update).markers_for(MESSAGE).row_outcome


async def test_an_add_step_click_adds_a_leaf_and_its_combine_and_counts_them(
    stub_api: StubAPI, site_reads: list[UUID], written: list[object]
) -> None:
    stub_api.wdk.answer_size = 410
    session = session_with(leaf("a", params=_PF), {"a": 100})
    row = FollowUpRow(
        id="r1",
        label="Keep those in P. falciparum 3D7",
        kind="add_step",
        search_name="GenesByTaxon",
        parameters={"organism": ["Plasmodium falciparum 3D7"]},
        operator=CombineOp.INTERSECT,
    )
    state = _state(row)

    command = await apply_row(state, runtime=_runtime(session))

    graph = session.get_graph(None)
    assert graph is not None
    root = graph.steps[graph.primary_root_id() or ""]
    assert (command.goto, len(graph.steps), root.operator, root.primary_input_id) == (
        "single",
        3,
        CombineOp.INTERSECT,
        "a",
    )
    assert [op for *_, op in stub_api.combines()] == ["INTERSECT"]
    assert _outcome(update_of(command)) == RowOutcome(applied=True, row=row, count=410)
    assert _domain(update_of(command)).markers_for(MESSAGE).changed_strategy is True
    assert site_reads == [state.conversation_id]
    [snapshot] = chunks_of(written)
    assert (
        snapshot["type"],
        snapshot["data"]["strategyId"],
        snapshot["data"]["geneCount"],
    ) == ("data-graph-snapshot", graph.id, 410)


async def test_a_click_the_site_did_not_answer_applies_nothing(
    stub_api: StubAPI, monkeypatch: pytest.MonkeyPatch, written: list[object]
) -> None:
    async def _unread(
        *, session: StrategySession, conversation_id: UUID, db_session_factory: Any
    ) -> SiteRead:
        del session, conversation_id, db_session_factory
        return SiteRead(not_read=Unread(reason="the site did not answer"))

    monkeypatch.setattr(apply_row_node, "read_the_site_into_the_thread", _unread)
    session = session_with(leaf("a", params=_PF), {"a": 100})
    row = FollowUpRow(
        id="r1",
        label="Keep those in P. falciparum 3D7",
        kind="add_step",
        search_name="GenesByTaxon",
        operator=CombineOp.INTERSECT,
    )

    command = await apply_row(_state(row), runtime=_runtime(session))

    assert _outcome(update_of(command)) == RowOutcome(
        applied=False, row=row, reason=SITE_NOT_READ
    )
    assert (stub_api.step_writes(), written) == ([], [])


async def test_a_click_closes_the_row_and_clears_the_click(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del stub_api, site_reads
    session = session_with(leaf("a", params=_PF), {"a": 100})
    row = FollowUpRow(
        id="r1",
        label="Add P. vivax genes",
        kind="add_step",
        search_name="GenesByTaxon",
        parameters={"organism": ["Plasmodium vivax P01"]},
        operator=CombineOp.UNION,
    )
    update = update_of(await apply_row(_state(row), runtime=_runtime(session)))
    rows = _domain(update).follow_ups
    assert (update["clicked_row"], rows.rows, rows.issued) == (None, (), 1)


async def test_a_change_row_whose_step_moved_on_the_site_applies_nothing(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    stored = session_with(leaf("a", params=_PF), {"a": 100})
    graph = stored.get_graph(None)
    assert graph is not None
    row = _change_organism(step_revision(graph.steps, "a"), "r2")
    moved = session_with(leaf("a", params=_PV), {"a": 100})

    command = await apply_row(_state(row), runtime=_runtime(moved))

    assert _outcome(update_of(command)) == RowOutcome(
        applied=False, row=row, reason="stale"
    )
    assert (stub_api.step_writes(), len(site_reads)) == ([], 1)


async def test_a_change_value_click_writes_the_stored_value(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del site_reads
    session = session_with(leaf("a", params=_PF), {"a": 100})
    graph = session.get_graph(None)
    assert graph is not None
    row = _change_organism(step_revision(graph.steps, "a"))

    command = await apply_row(_state(row), runtime=_runtime(session))

    assert _outcome(update_of(command)) == RowOutcome(applied=True, row=row, count=100)
    assert graph.steps["a"].parameters == _PV
    assert stub_api.step_ids("update_step_search_config") == {100}


async def test_a_change_value_click_gives_the_step_the_name_its_row_states(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del site_reads
    named = leaf("a", params=_PF).model_copy(update={"display_name": "Falciparum"})
    session = session_with(named, {"a": 100})
    graph = session.get_graph(None)
    assert graph is not None
    row = _change_organism(step_revision(graph.steps, "a")).model_copy(
        update={"step_name": "Vivax"}
    )

    command = await apply_row(_state(row), runtime=_runtime(session))

    assert _outcome(update_of(command)) == RowOutcome(applied=True, row=row, count=100)
    step = graph.steps["a"]
    assert (step.parameters, step.display_name) == (_PV, "Vivax")
    names = [
        call.kwargs["custom_name"] for call in stub_api.named("update_step_properties")
    ]
    assert names == ["Vivax"]


async def test_a_row_id_no_longer_open_applies_nothing_and_keeps_the_words(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    session = session_with(leaf("a", params=_PF), {"a": 100})
    row = FollowUpRow(
        id="r1",
        label="Keep those in P. falciparum 3D7",
        kind="add_step",
        search_name="GenesByTaxon",
        operator=CombineOp.INTERSECT,
    )
    state = _state(row, clicked="r9")

    command = await apply_row(state, runtime=_runtime(session))

    update = update_of(command)
    assert (command.goto, _outcome(update), update["clicked_row"]) == (
        "single",
        None,
        None,
    )
    assert "user_prompt" not in update
    assert (stub_api.step_writes(), site_reads) == ([], [])


async def test_a_remove_step_click_runs_without_an_approval_card(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del site_reads
    session = session_with(
        combine("c", leaf("a", params=_PF), leaf("b", params=_PV), CombineOp.UNION),
        {"a": 100, "b": 200, "c": 300},
    )
    graph = session.get_graph(None)
    assert graph is not None
    row = FollowUpRow(
        id="r3",
        label="Drop GenesByTaxon",
        kind="remove_step",
        target_step_id="b",
        action_words="Drop GenesByTaxon",
        target_revision=step_revision(graph.steps, "b"),
    )

    command = await apply_row(_state(row), runtime=_runtime(session))

    update = update_of(command)
    assert _outcome(update) == RowOutcome(applied=True, row=row, count=100)
    assert (sorted(graph.steps), update.get("pending_approval")) == (["a"], None)
    assert stub_api.step_ids("delete_step") == {200, 300}


async def test_a_replace_step_click_puts_the_stored_search_in_its_place(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del site_reads
    session = session_with(
        combine("c", leaf("a", params=_PF), leaf("b", params=_PF), CombineOp.UNION),
        {"a": 100, "b": 200, "c": 300},
    )
    graph = session.get_graph(None)
    assert graph is not None
    row = FollowUpRow(
        id="r1",
        label="Replace GenesByTaxon with Organism (Organism: Plasmodium vivax P01)",
        kind="replace_step",
        search_name="GenesByTaxon",
        parameters={"organism": ["Plasmodium vivax P01"]},
        target_step_id="b",
        action_words="Replace GenesByTaxon with Organism (Organism: Plasmodium vivax P01)",
        target_revision=step_revision(graph.steps, "b"),
    )

    command = await apply_row(_state(row), runtime=_runtime(session))

    assert _outcome(update_of(command)) == RowOutcome(applied=True, row=row, count=100)
    secondary = graph.steps["c"].secondary_input_id or ""
    assert (secondary in {"", "b"}, graph.steps[secondary].parameters) == (False, _PV)
    assert graph.steps[secondary].display_name == "Organism"
    assert stub_api.created_searches() == ["GenesByTaxon"]


async def test_the_finish_row_hands_its_words_to_the_agent(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    label = FINISH_LABEL
    row = FollowUpRow(id="r4", label=label, kind="finish")
    state = _state(row).model_copy(update={"user_prompt": "typed words"})

    command = await apply_row(
        state, runtime=_runtime(StrategySession(site_id="plasmodb"))
    )

    update = update_of(command)
    assert (update["user_prompt"], _outcome(update)) == (label, None)
    assert [part.text for part in update["user_parts"]] == [label]
    assert (stub_api.step_writes(), site_reads) == ([], [])


async def test_a_build_row_click_picks_its_reading_and_writes_nothing(
    stub_api: StubAPI, site_reads: list[UUID], written: list[object]
) -> None:
    row = FollowUpRow(
        id="r1", label=f"{BUILD_OPENING}Kinases", kind="build", reading="Kinases"
    )

    command = await apply_row(
        _state(row), runtime=_runtime(StrategySession(site_id="plasmodb"))
    )

    markers = _domain(update_of(command)).markers_for(MESSAGE)
    assert (command.goto, markers.picked_reading, markers.row_outcome) == (
        "single",
        "Kinases",
        None,
    )
    assert (site_reads, stub_api.step_writes(), written) == ([], [], [])


def _onto_row(revision: str, root: str = "a") -> FollowUpRow:
    return FollowUpRow(
        id="r1",
        label=f"{BUILD_ONTO_OPENING}Essential",
        kind="build",
        reading="Essential",
        operator=CombineOp.INTERSECT,
        target_step_id=root,
        target_revision=revision,
    )


async def test_a_build_onto_row_click_picks_its_reading_and_leaves_the_strategy(
    stub_api: StubAPI, site_reads: list[UUID], written: list[object]
) -> None:
    session = session_with(leaf("a", params=_PF), {"a": 100})
    graph = session.get_graph(None)
    assert graph is not None
    row = _onto_row(step_revision(graph.steps, "a"))
    state = _state(row)

    command = await apply_row(state, runtime=_runtime(session))

    markers = _domain(update_of(command)).markers_for(MESSAGE)
    assert (command.goto, markers.picked_reading, markers.row_outcome) == (
        "single",
        "Essential",
        None,
    )
    assert (list(graph.steps), site_reads) == (["a"], [state.conversation_id])
    assert (stub_api.step_writes(), written) == ([], [])


async def test_a_build_onto_row_whose_root_moved_is_refused_as_stale(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del site_reads
    session = session_with(leaf("a", params=_PV), {"a": 100})
    held = session_with(leaf("a", params=_PF), {"a": 100}).get_graph(None)
    assert held is not None
    row = _onto_row(step_revision(held.steps, "a"))

    command = await apply_row(_state(row), runtime=_runtime(session))

    markers = _domain(update_of(command)).markers_for(MESSAGE)
    assert (markers.picked_reading, markers.row_outcome) == (
        None,
        RowOutcome.refused(row, STALE),
    )
    assert stub_api.step_writes() == []


async def test_a_change_value_on_a_combine_is_refused_by_the_stated_op_reader(
    stub_api: StubAPI, site_reads: list[UUID]
) -> None:
    del site_reads
    session = session_with(
        combine("c", leaf("a", params=_PF), leaf("b", params=_PV), CombineOp.UNION),
        {"a": 100, "b": 200, "c": 300},
    )
    graph = session.get_graph(None)
    assert graph is not None
    row = FollowUpRow(
        id="r5",
        label="Set Organism to Plasmodium vivax P01 in Combine",
        kind="change_value",
        target_step_id="c",
        action_words="Set Organism to Plasmodium vivax P01 in Combine",
        parameters={"organism": ["Plasmodium vivax P01"]},
        target_revision=step_revision(graph.steps, "c"),
    )

    outcome = _outcome(
        update_of(await apply_row(_state(row), runtime=_runtime(session)))
    )

    assert outcome == RowOutcome(
        applied=False, row=row, reason="No step 'c' runs a search. Steps: ['a', 'b']."
    )
    assert stub_api.step_writes() == []


async def test_a_row_refused_after_it_wrote_records_the_write(
    stub_api: StubAPI,
    site_reads: list[UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del stub_api, site_reads
    session = session_with(leaf("a", params=_PF), {"a": 100})
    graph = session.get_graph(None)
    assert graph is not None
    row = _change_organism(step_revision(graph.steps, "a"))

    async def _half_written(
        clicked: FollowUpRow, written: StrategyGraph, deps: object, held: object
    ) -> RowOutcome:
        del deps, held
        written.steps["b"] = StrategyStep(
            id="b", kind=StepKind.SEARCH, search_name="GenesByTaxon"
        )
        return RowOutcome.refused(clicked, "b: the site refused the step")

    monkeypatch.setattr(apply_row_node, "apply_the_row", _half_written)

    command = await apply_row(_state(row), runtime=_runtime(session))

    markers = _domain(update_of(command)).markers_for(MESSAGE)
    assert (
        markers.changed_strategy,
        [search.step_id for search in markers.added_searches],
    ) == (True, ["b"])
