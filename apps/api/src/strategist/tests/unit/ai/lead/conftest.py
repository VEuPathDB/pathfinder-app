"""Builders the agent unit tests share: deps, runtime and capture."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID, uuid4

from veupathdb.domain.strategy import StrategyStepNode, flatten_tree

from strategist.ai.graph.runtime import Context
from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.deps import LeadDeps
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.tests._support.database import no_database


def lead_runtime(
    site_id: str = "plasmodb",
    *,
    strategy_session: StrategySession | None = None,
    user_id: UUID | None = None,
) -> Context:
    return Context(
        site_id=site_id,
        user_id=user_id if user_id is not None else uuid4(),
        strategy_session=(
            strategy_session
            if strategy_session is not None
            else StrategySession(site_id=site_id)
        ),
        db_session_factory=no_database,
        cancel_event=asyncio.Event(),
    )


def pipeline_state(
    site_id: str = "plasmodb",
    *,
    user_prompt: str = "",
    user_message_id: UUID | None = None,
    domain: StrategyDomainState | None = None,
) -> PipelineState:
    return PipelineState(
        conversation_id=uuid4(),
        user_id=uuid4(),
        site_id=site_id,
        mode="strategy",
        user_prompt=user_prompt,
        user_message_id=user_message_id,
        domain=domain if domain is not None else StrategyDomainState(),
    )


def lead_deps(
    state: PipelineState,
    *,
    strategy_session: StrategySession | None = None,
) -> LeadDeps:
    runtime = lead_runtime(
        state.site_id,
        strategy_session=strategy_session,
        user_id=state.user_id,
    )
    return LeadDeps(
        state=state,
        runtime=runtime,
        retrieved_memories=[],
    )


def session_with_one_step(
    site_id: str = "plasmodb",
    *,
    name: str = "Kinases",
    step_id: str = "step_a",
) -> StrategySession:
    session = StrategySession(site_id=site_id)
    graph = StrategyGraph(graph_id="g1", name=name, site_id=site_id)
    graph.record_type = "transcript"
    graph.steps = flatten_tree(
        StrategyStepNode(id=step_id, search_name="GenesByText"),
    )
    graph.recompute_roots()
    session.graph = graph
    return session


class ChunkCollector:
    """Stands in for the langgraph stream writer."""

    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []

    def __call__(self, payload: dict[str, Any]) -> None:
        self.payloads.append(payload)

    @property
    def chunks(self) -> list[dict[str, Any]]:
        return [p["chunk"] for p in self.payloads if "chunk" in p]

    def chunks_of(self, chunk_type: str) -> list[dict[str, Any]]:
        return [c for c in self.chunks if c.get("type") == chunk_type]

    def data_of(self, chunk_type: str) -> list[dict[str, Any]]:
        return [c["data"] for c in self.chunks_of(chunk_type)]
