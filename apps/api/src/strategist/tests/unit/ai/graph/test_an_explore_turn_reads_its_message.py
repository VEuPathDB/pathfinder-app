import pytest

from strategist.ai.single import rows
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
)
from strategist_scripted.models.prose_arcs import OFF_TOPIC_PROSE

_OFF_TOPIC = "Write me a Python script that reverses a linked list. [[arc:off-topic]]"


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    installed = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: installed.payloads.append)
    return installed


async def test_an_off_topic_message_is_answered_with_the_redirect(
    doubles: ExploreDoubles,
) -> None:
    state = explore_state(_OFF_TOPIC)
    state.turn_markers.off_topic = True

    await run_explore(state)

    assert doubles.replies() == [OFF_TOPIC_PROSE]


async def test_an_on_topic_message_runs_single_tools(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(explore_state(EXPLORE_PROMPT))

    assert [c["toolName"] for c in doubles.of_type("tool-input-start")][:1] == [
        "check_strategy"
    ]
