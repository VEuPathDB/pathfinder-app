import pytest

from strategist.ai.single import rows
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
)


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    installed = install_explore_doubles(monkeypatch)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: installed.payloads.append)
    return installed


async def test_an_on_topic_message_runs_single_tools(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(explore_state(EXPLORE_PROMPT))

    assert [c["toolName"] for c in doubles.of_type("tool-input-start")][:1] == [
        "check_strategy"
    ]
