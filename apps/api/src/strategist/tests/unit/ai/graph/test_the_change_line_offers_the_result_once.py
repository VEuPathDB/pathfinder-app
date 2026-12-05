from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import pytest
from pydantic import BaseModel, ConfigDict
from veupathdb.wdk import WDKStepTree

from strategist.ai.graph._result_preview import show_a_changed_result
from strategist.ai.graph.turn_records import TurnMarkers
from strategist.ai.tools.standalone import export
from strategist.domain.result_line import RESULT_LINE_PART, ResultLine, TurnFile
from strategist.domain.strategy.session import StrategySession
from strategist.services.export.step_report import ReportPlan
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.explore_turns import ExploreDoubles
from strategist.tests.unit.ai._single_thread import SingleThread, mock_turn, stub_api
from strategist.tests.unit.ai._single_turns import empty_strategy, held_strategy
from strategist.tests.unit.ai.tools._strategy_edit_stubs import StubAPI
from strategist_scripted.models.single_arcs import (
    EXPLORE_EXPORT_ARC,
    SINGLE_EXPORT_ARC,
)

__all__ = ["mock_turn", "stub_api"]

_THREAD = UUID("00000000-0000-0000-0000-000000000001")
_RESULT = f"/strategist/api/v1/exports/conversations/{_THREAD}/result"


class _Sent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: str
    data: ResultLine | None = None
    url: str | None = None

    def shown(self) -> tuple[str, str | None]:
        return (self.type, self.url if self.data is None else self.data.download_url)


def _built() -> StrategySession:
    session = held_strategy()
    sync = ensure_sync_state(session)
    sync.wdk_step_tree = WDKStepTree(step_id=300)
    sync.wdk_strategy_id = 55
    return session


def _shown(markers: TurnMarkers) -> list[tuple[str, str | None]]:
    sent: list[dict[str, object]] = []
    show_a_changed_result(sent.append, _built(), markers, _THREAD)
    return [_Sent.model_validate(item["chunk"]).shown() for item in sent]


def _exported(*files: TurnFile, changed: bool) -> TurnMarkers:
    markers = TurnMarkers()
    if changed:
        markers.record_strategy_write()
    for file in files:
        markers.record_file(file)
    return markers


def _csv(query: str) -> TurnFile:
    return TurnFile(url=f"{_RESULT}?{query}", media_type="text/csv")


def test_the_result_line_links_to_the_root_step_it_counts() -> None:
    assert _shown(_exported(changed=True)) == [
        (RESULT_LINE_PART, f"{_RESULT}?format=csv&step=300")
    ]


def test_an_export_of_the_change_lines_file_shows_no_second_link() -> None:
    same = _csv("format=csv&step=300")

    assert _shown(_exported(same, changed=True)) == [(RESULT_LINE_PART, same.url)]


def test_an_export_with_other_columns_keeps_its_link_under_the_change_line() -> None:
    other = _csv("format=csv&step=300&columns=gene_product")

    assert _shown(_exported(other, changed=True))[1:] == [("file", other.url)]


def test_an_export_in_a_turn_that_changed_nothing_keeps_its_link() -> None:
    same = _csv("format=csv&step=300")

    assert _shown(_exported(same, changed=False)) == [("file", same.url)]


def test_a_turn_shows_each_file_once() -> None:
    markers = _exported(_csv("format=csv&step=100"), changed=False)
    _shown(markers)

    assert _shown(markers) == []


@pytest.fixture
def planned(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _plan(
        site_id: str, wdk_step_id: int, columns: Sequence[str] = ()
    ) -> ReportPlan:
        del site_id
        return ReportPlan(
            wdk_step_id=wdk_step_id,
            record_class="transcript",
            columns=("primary_key", *columns),
            record_count=479,
        )

    monkeypatch.setattr(export, "plan_step_report", _plan)


def _root_of(session: StrategySession) -> int | None:
    sync = session.sync_state
    return None if sync is None else sync.wdk_root_step_id


@pytest.mark.usefixtures("planned")
async def test_a_build_turn_that_exports_its_result_offers_it_once(
    mock_turn: ExploreDoubles, stub_api: StubAPI
) -> None:
    session = empty_strategy()

    await SingleThread(session).send(
        user_prompt=f"Every gene as a file [[arc:{SINGLE_EXPORT_ARC}]]"
    )

    [line] = mock_turn.of_type(RESULT_LINE_PART)
    assert (stub_api.created_searches(), mock_turn.of_type("file")) == (
        ["GenesByTaxon"],
        [],
    )
    assert str(line["data"]["downloadUrl"]).endswith(
        f"format=csv&step={_root_of(session)}"
    )


@pytest.mark.usefixtures("planned", "stub_api")
async def test_an_explore_turn_shows_the_file_it_exported(
    mock_turn: ExploreDoubles,
) -> None:
    thread = SingleThread(_built())

    await thread.send(
        mode="explore",
        user_prompt=f"The result as a file [[arc:{EXPLORE_EXPORT_ARC}]]",
    )

    thread_exports = (
        f"/strategist/api/v1/exports/conversations/{thread.conversation_id}"
    )
    assert [chunk["url"] for chunk in mock_turn.of_type("file")] == [
        f"{thread_exports}/result?format=csv&step=300"
    ]
