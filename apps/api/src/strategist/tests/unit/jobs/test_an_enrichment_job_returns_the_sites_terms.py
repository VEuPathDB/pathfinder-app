from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from assistant_core.tasks.progress import TaskProgressEmitter

from strategist.ai.graph.runtime import Context
from strategist.domain.strategy.session import StrategySession
from strategist.jobs.impls.enrichment_impl import run_enrichment_impl
from strategist.services.enrichment import StepEnrichment
from strategist.tests._support.database import no_database
from strategist.tests._support.enrichment_wire import SITE, recorded_enrichment


def _context() -> Context:
    return Context(
        site_id=SITE,
        user_id=uuid4(),
        strategy_session=StrategySession(site_id=SITE),
        db_session_factory=no_database,
        cancel_event=asyncio.Event(),
    )


async def test_the_job_returns_the_terms_the_agent_reads_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    told: list[str] = []

    async def _told(
        self: TaskProgressEmitter,
        *,
        percent: float,
        message: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        del self, percent, data
        told.append(message)

    monkeypatch.setattr(TaskProgressEmitter, "update", _told)
    with recorded_enrichment() as wire:
        returned = await run_enrichment_impl(
            context=_context(),
            task_id=uuid4(),
            progress=TaskProgressEmitter(
                task_id=uuid4(), conversation_id=uuid4(), session_factory=no_database
            ),
            memory_store=None,
            wdk_step_id=wire.step_id,
            analyses=["pathway"],
            organism=None,
            step_name="the result",
        )

    enriched = StepEnrichment.model_validate(returned)
    assert [(a.analysis_type, a.terms_found) for a in enriched.analyses] == [
        ("pathway", 2)
    ]
    assert (returned["wdkStepId"], returned["stepName"]) == (wire.step_id, "the result")
    assert told == ["Running the site's enrichment analyses", "Enrichment complete"]
