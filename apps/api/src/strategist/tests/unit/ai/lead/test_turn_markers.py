"""What marks a turn as having written to the strategy, and as having checked it."""

from __future__ import annotations

from uuid import uuid4

import pytest
from assistant_core.conversation.serde import build_checkpoint_serde
from pydantic_ai.exceptions import ModelRetry

from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.graph.turn_records import CreatedControlSet, TurnMarkers
from strategist.ai.lead.lead_tools import clear_strategy
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.tools.standalone import conversation
from strategist.assistants.strategist_spec import STRATEGIST_CHECKPOINT_TYPES
from strategist.domain.follow_ups import FollowUpRow, RowOutcome
from strategist.domain.strategy.step_words import AddedSearch
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    session_with_one_step,
)


def _clearing_deps() -> LeadDeps:
    """A turn on a thread that holds one step."""
    state = pipeline_state(user_prompt="Scrap it and start over.")
    state.user_message_id = uuid4()
    return lead_deps(state, strategy_session=session_with_one_step())


def _step_ids(deps: LeadDeps) -> list[str]:
    graph = deps.runtime.strategy_session.get_graph(None)
    return [] if graph is None else sorted(graph.steps)


def test_a_turn_that_wrote_nothing_changed_no_strategy() -> None:
    assert TurnMarkers().changed_strategy is False


def test_a_built_turn_changed_the_strategy() -> None:
    assert TurnMarkers(built=True).changed_strategy is True


def test_an_edited_turn_changed_the_strategy() -> None:
    assert TurnMarkers(edited=True).changed_strategy is True


_ROW = FollowUpRow(id="r1", label="Explain how the count was reached", kind="other")


def test_an_applied_row_changed_the_strategy() -> None:
    markers = TurnMarkers(row_outcome=RowOutcome(applied=True, row=_ROW))

    assert markers.changed_strategy is True


def test_a_refused_row_changed_no_strategy() -> None:
    markers = TurnMarkers(row_outcome=RowOutcome.refused(_ROW, "the step moved"))

    assert markers.changed_strategy is False


def test_a_strategy_write_marks_the_turn_edited() -> None:
    markers = TurnMarkers()

    markers.record_strategy_write()
    markers.record_strategy_write()

    assert (markers.strategy_writes, markers.edited) == (2, True)


def test_each_change_is_previewed_once() -> None:
    markers = TurnMarkers(row_outcome=RowOutcome(applied=True, row=_ROW))

    taken = [markers.take_unpreviewed_change(), markers.take_unpreviewed_change()]
    markers.record_strategy_write()
    taken.append(markers.take_unpreviewed_change())

    assert taken == [True, False, True]


def test_a_turn_that_changed_nothing_has_nothing_to_preview() -> None:
    assert TurnMarkers().take_unpreviewed_change() is False


def test_the_added_record_holds_only_the_steps_that_stand() -> None:
    markers = TurnMarkers()
    first, second, third = (
        AddedSearch(step_id=s, search_display_name=s) for s in ("a", "b", "c")
    )

    markers.record_added_searches([first, second], standing={"a", "b"})
    markers.record_added_searches([third], standing={"a", "c"})

    assert [s.step_id for s in markers.added_searches] == ["a", "c"]


def test_a_turn_that_built_nothing_has_no_unverified_build() -> None:
    assert TurnMarkers().build_unverified is False


def test_a_build_no_pass_checked_is_unverified() -> None:
    assert TurnMarkers(built=True).build_unverified is True


def test_a_verified_build_is_not_unverified() -> None:
    assert TurnMarkers(built=True, verified=True).build_unverified is False


def test_a_dispatched_verification_settles_the_build() -> None:
    """A dispatch that reported failure already checked the build."""
    markers = TurnMarkers(built=True, verification_dispatched=True)

    assert markers.build_unverified is False


def test_a_verification_that_stopped_leaves_the_build_unverified() -> None:
    markers = TurnMarkers(
        built=True, verification_dispatched=True, verification_stopped=True
    )

    assert markers.build_unverified is True


@pytest.fixture
def no_persistence(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clear runs against the in-memory graph and writes no row."""

    async def _persisted(**_kwargs: object) -> None:
        return None

    monkeypatch.setattr(
        conversation, "persist_strategy_ast_to_conversation", _persisted
    )


@pytest.mark.asyncio
@pytest.mark.usefixtures("no_persistence")
async def test_a_cleared_strategy_marks_the_turn() -> None:
    deps = _clearing_deps()

    await clear_strategy(
        run_context_for(deps),
        confirm=True,
        reply="I will make this change and report what it takes with it.",
    )

    assert _step_ids(deps) == []
    assert deps.state.turn_markers.edited is True
    assert deps.state.turn_markers.changed_strategy is True


@pytest.mark.asyncio
@pytest.mark.usefixtures("no_persistence")
async def test_an_unconfirmed_clear_marks_nothing() -> None:
    deps = _clearing_deps()

    with pytest.raises(ModelRetry):
        await clear_strategy(
            run_context_for(deps),
            confirm=False,
            reply="I will make this change and report what it takes with it.",
        )

    assert _step_ids(deps) == ["step_a"]
    assert deps.state.turn_markers.edited is False
    assert deps.state.turn_markers.changed_strategy is False


def test_what_a_turn_saved_survives_the_checkpoint_serializer() -> None:
    """A turn parked on a worker resumes with the record of what it wrote."""
    markers = TurnMarkers(message_id=uuid4())
    markers.record_control_set(CreatedControlSet(id="cs-1", name="rhoptry controls"))
    markers.record_gene_set(
        CreatedGeneSet(
            id="gs-2",
            name="rhoptry positives",
            gene_count=102,
            record_type="transcript",
        ),
    )
    serde = build_checkpoint_serde(STRATEGIST_CHECKPOINT_TYPES)
    domain = StrategyDomainState(turn_markers=markers)

    resumed = serde.loads_typed(serde.dumps_typed(domain)).turn_markers

    assert [(c.id, c.name) for c in resumed.created_control_sets] == [
        ("cs-1", "rhoptry controls"),
    ]
    assert [
        (g.id, g.name, g.gene_count, g.record_type) for g in resumed.created_gene_sets
    ] == [("gs-2", "rhoptry positives", 102, "transcript")]
