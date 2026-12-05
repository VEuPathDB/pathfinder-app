from __future__ import annotations

import pytest

from strategist.ai.conversation.work_log import WorkLog
from strategist.domain.work_lines import WorkLines
from strategist.tests._support.explore_turns import (
    EXPLORE_PROMPT,
    NO_READING_PROMPT,
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
    serve_recorded_readings,
)
from strategist_scripted.models.reasons import SCRIPTED_REASON


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    serve_recorded_readings(monkeypatch)
    return install_explore_doubles(monkeypatch)


def _logged(doubles: ExploreDoubles) -> WorkLines:
    log = WorkLog()
    for chunk in doubles.chunks():
        log.saw(chunk)
    return WorkLines(
        lines=[line for shown in log.shown.values() for line in shown.lines]
    )


async def test_a_counted_proposal_is_one_line_in_the_sites_words_and_the_agents(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(explore_state(EXPLORE_PROMPT))

    [call_id] = [
        part["toolCallId"]
        for part in doubles.of_type("tool-input-available")
        if part["toolName"] == "propose_readings"
    ]
    [said] = [
        part["data"]["summary"]
        for part in doubles.of_type("data-tool-summary")
        if part["data"]["toolCallId"] == call_id
    ]
    [line] = _logged(doubles).lines
    assert (line.action, line.result, line.reason, line.status, line.call_ids) == (
        "Counted plans",
        said,
        SCRIPTED_REASON,
        "ok",
        [call_id],
    )


async def test_a_turn_that_calls_no_tool_shows_no_line(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(explore_state(NO_READING_PROMPT))

    assert _logged(doubles).lines == []
