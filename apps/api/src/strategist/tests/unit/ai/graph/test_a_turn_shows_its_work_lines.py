from __future__ import annotations

from collections.abc import Sequence

import pytest

from strategist.ai.conversation.work_log import WorkLog
from strategist.ai.single import rows
from strategist.domain.follow_ups import FollowUpRow
from strategist.domain.work_lines import WorkLines
from strategist.tests._support.explore_turns import (
    ExploreDoubles,
    explore_state,
    install_explore_doubles,
    run_explore,
    serve_recorded_readings,
)
from strategist.tests.unit.ai._row_catalog import install_row_catalog
from strategist.tests.unit.ai._single_turns import empty_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import install_stub_api
from strategist_scripted.models.reasons import SCRIPTED_REASON
from strategist_scripted.models.single_arcs import SINGLE_BUILD_ARC


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> ExploreDoubles:
    serve_recorded_readings(monkeypatch)
    installed = install_explore_doubles(monkeypatch)
    install_stub_api(monkeypatch)
    install_row_catalog(monkeypatch)

    async def _uncounted(
        _ctx: object, stated: Sequence[FollowUpRow], _graph: object
    ) -> list[int | None]:
        return [None for _ in stated]

    monkeypatch.setattr(rows, "measured_counts", _uncounted)
    monkeypatch.setattr(rows, "get_stream_writer", lambda: installed.payloads.append)
    return installed


def _logged(doubles: ExploreDoubles) -> WorkLines:
    log = WorkLog()
    for chunk in doubles.chunks():
        log.saw(chunk)
    return WorkLines(
        lines=[line for shown in log.shown.values() for line in shown.lines]
    )


async def test_a_built_step_is_one_line_in_the_sites_words_and_the_agents(
    doubles: ExploreDoubles,
) -> None:
    await run_explore(
        explore_state(f"Find every gene [[arc:{SINGLE_BUILD_ARC}]]"),
        strategy_session=empty_strategy(),
    )

    [call_id] = [
        part["toolCallId"]
        for part in doubles.of_type("tool-input-available")
        if part["toolName"] == "build_strategy"
    ]
    [said] = [
        part["data"]["result"]
        for part in doubles.of_type("data-tool-summary")
        if part["data"]["toolCallId"] == call_id
    ]
    built = [line for line in _logged(doubles).lines if call_id in line.call_ids]
    assert len(built) == 1
    [line] = built
    assert (line.action, line.result, line.reason, line.status, line.call_ids) == (
        "Built the strategy",
        said,
        SCRIPTED_REASON,
        "ok",
        [call_id],
    )


async def test_a_turn_that_calls_no_tool_shows_no_line(
    doubles: ExploreDoubles,
) -> None:
    state = explore_state("Write a poem [[arc:off-topic]]")
    state.turn_markers.off_topic = True
    await run_explore(state)

    assert _logged(doubles).lines == []
