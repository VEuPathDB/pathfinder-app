"""What marks a turn as having written to the strategy, and as having checked it."""

from __future__ import annotations

from uuid import uuid4

from assistant_core.conversation.serde import build_checkpoint_serde

from strategist.ai.agents.state import CreatedGeneSet
from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.graph.turn_records import CreatedControlSet, TurnMarkers
from strategist.assistants.strategist_spec import STRATEGIST_CHECKPOINT_TYPES
from strategist.domain.follow_ups import FollowUpRow, RowOutcome
from strategist.domain.strategy.step_words import AddedSearch


def test_a_turn_that_wrote_nothing_changed_no_strategy() -> None:
    assert TurnMarkers().changed_strategy is False


def test_an_edited_turn_changed_the_strategy() -> None:
    assert TurnMarkers(edited=True).changed_strategy is True


_ROW = FollowUpRow(
    id="r1",
    label="Drop the first search",
    kind="remove_step",
    target_step_id="a",
    action_words="Drop a",
    target_revision="rev-a",
)


def test_a_refused_row_changed_no_strategy() -> None:
    markers = TurnMarkers(row_outcome=RowOutcome.refused(_ROW, "the step moved"))

    assert markers.changed_strategy is False


def test_a_strategy_write_marks_the_turn_edited() -> None:
    markers = TurnMarkers()

    markers.record_strategy_write()
    markers.record_strategy_write()

    assert (markers.strategy_writes, markers.edited) == (2, True)


def test_each_change_is_previewed_once() -> None:
    markers = TurnMarkers()
    markers.record_strategy_write()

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


def test_a_criterion_the_site_lacks_survives_a_park() -> None:
    markers = TurnMarkers()
    markers.unavailable_criteria.note("GPI anchor", "GPI anchored", found=False)
    serde = build_checkpoint_serde(STRATEGIST_CHECKPOINT_TYPES)

    resumed = serde.loads_typed(
        serde.dumps_typed(StrategyDomainState(turn_markers=markers))
    ).turn_markers

    assert [(c.criterion, c.query) for c in resumed.unavailable_criteria.listed()] == [
        ("GPI anchor", "GPI anchored")
    ]
