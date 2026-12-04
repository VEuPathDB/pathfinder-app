from __future__ import annotations

from dataclasses import dataclass, field, replace

import pytest
from assistant_core.platform.db import DBSessionFactory
from pydantic_ai import RunContext

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single import replacing
from strategist.domain.strategy.session import StrategySession
from strategist.services.strategies.sync_state import ensure_sync_state
from strategist.tests._support.database import no_database
from strategist.tests._support.explore_turns import chunks_of
from strategist.tests._support.run_context import lead_run_context
from strategist.tests.unit.ai.tools._spec_contradiction_case import (
    serve_the_case_reads,
)
from strategist.tests.unit.ai.tools._strategy_edit_stubs import (
    StubAPI,
    combine,
    install_stub_api,
    leaf,
    session_with,
)

REPLACE_QUESTION = "Replace the current strategy (3 steps, 410 genes) with a new one?"


@dataclass
class Asked:
    payloads: list[object] = field(default_factory=list)

    def summaries(self) -> list[str]:
        return [
            str(chunk["data"]["summary"])
            for chunk in chunks_of(self.payloads)
            if chunk["type"] == "data-tool-summary"
        ]


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> Asked:
    held = Asked()
    monkeypatch.setattr(replacing, "get_stream_writer", lambda: held.payloads.append)
    return held


@pytest.fixture
def stub_api(monkeypatch: pytest.MonkeyPatch) -> StubAPI:
    api = install_stub_api(monkeypatch)
    serve_the_case_reads(monkeypatch)
    return api


def held_strategy() -> StrategySession:
    session = session_with(
        combine("c", leaf("a"), leaf("b")), {"a": 100, "b": 200, "c": 300}
    )
    ensure_sync_state(session).step_counts = {"a": 900, "b": 650, "c": 410}
    return session


def empty_strategy() -> StrategySession:
    session = session_with(leaf("x"), {})
    graph = session.graph
    assert graph is not None
    graph.steps.clear()
    graph.recompute_roots()
    return session


def single_context(
    session: StrategySession,
    *,
    tool_call_id: str = "call-write",
    db_session_factory: DBSessionFactory = no_database,
) -> RunContext[LeadDeps]:
    ctx = lead_run_context(
        strategy_session=session,
        tool_call_id=tool_call_id,
        db_session_factory=db_session_factory,
    )
    ctx.deps.runtime = replace(ctx.deps.runtime, build_agent="single")
    return ctx


def approved(ctx: RunContext[LeadDeps]) -> RunContext[LeadDeps]:
    return replace(ctx, tool_call_approved=True)


__all__ = [
    "REPLACE_QUESTION",
    "Asked",
    "approved",
    "asked",
    "empty_strategy",
    "held_strategy",
    "single_context",
    "stub_api",
]
