from __future__ import annotations

from collections.abc import Sequence
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb.wdk import WDKStepTree

from strategist.ai.tools.standalone import export
from strategist.ai.tools.standalone.export import export_result
from strategist.ai.tools.standalone.export_models import ExportedFile
from strategist.domain.strategy.session import StrategySession
from strategist.persistence.repositories import ConversationRepository
from strategist.services.conversations import result_export
from strategist.services.conversations.result_export import export_the_result
from strategist.services.export.links import ResultAsk
from strategist.services.export.step_report import (
    ReportFormat,
    ReportPlan,
    StepReport,
)
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests.unit.ai._single_turns import single_context
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    combine,
    leaf,
    session_with,
)


def _first_root() -> StrategySession:
    session = session_with(
        combine("c", leaf("a"), leaf("b")), {"a": 100, "b": 200, "c": 300}
    )
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=300)
    return session


def _root_moved() -> StrategySession:
    session = session_with(
        combine("d", combine("c", leaf("a"), leaf("b")), leaf("e")),
        {"a": 100, "b": 200, "c": 300, "d": 400, "e": 500},
    )
    ensure_sync_state(session).wdk_step_tree = WDKStepTree(step_id=400)
    return session


async def test_a_result_link_downloads_its_step_after_the_root_moves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _plan(
        site_id: str, wdk_step_id: int, columns: Sequence[str] = ()
    ) -> ReportPlan:
        del site_id
        return ReportPlan(
            wdk_step_id=wdk_step_id,
            record_class="transcript",
            columns=tuple(columns),
            record_count=410,
        )

    exported: list[int] = []

    async def _report(
        site_id: str,
        wdk_step_id: int,
        *,
        output_format: ReportFormat,
        columns: Sequence[str] = (),
    ) -> StepReport:
        del site_id
        exported.append(wdk_step_id)
        return StepReport(
            url="https://site/file",
            output_format=output_format,
            columns=tuple(columns),
            record_count=None,
        )

    async def _owned(*args: object) -> tuple[SimpleNamespace, None]:
        del args
        return SimpleNamespace(site_id="plasmodb"), None

    monkeypatch.setattr(export, "plan_step_report", _plan)
    monkeypatch.setattr(result_export, "export_step_report", _report)
    monkeypatch.setattr(result_export, "get_owned_thread", _owned)
    monkeypatch.setattr(result_export, "persisted_graph", lambda *args: None)
    monkeypatch.setattr(
        result_export, "build_strategy_session", lambda **kwargs: _root_moved()
    )

    answered = await export_result(single_context(_first_root()))
    link = ExportedFile.model_validate(answered.return_value).download_url
    ask = ResultAsk.model_validate(
        {
            name: values if name == "columns" else values[0]
            for name, values in parse_qs(urlsplit(link).query).items()
        }
    )
    await export_the_result(
        ConversationRepository(AsyncSession()), uuid4(), uuid4(), ask
    )

    assert exported == [300]
