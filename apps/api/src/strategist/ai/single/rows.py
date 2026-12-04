from __future__ import annotations

from typing import Literal

from assistant_core.graph.emit import emit_chunk
from assistant_core.platform.pydantic_base import CamelModel
from langgraph.config import get_stream_writer
from pydantic import Field, JsonValue, ValidationError
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.strategy import CombineOp, StrategyStep

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.follow_ups import (
    FINISH_LABEL,
    FOLLOW_UPS_PART,
    FollowUpRow,
    FollowUpRows,
)
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import not_a_step
from strategist.services.strategies.slow_searches import shows_no_count


class FollowUpRowIn(CamelModel):
    label: str = Field(
        description=(
            'The words under the reply. An add_step row joined by INTERSECT starts "Keep '
            'those", by UNION "Add", by MINUS "Remove those".'
        )
    )
    kind: Literal["add_step", "replace_step", "remove_step", "change_value", "other"]
    search_name: str | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    operator: CombineOp | None = Field(
        default=None,
        description="How an add_step row joins the current result.",
    )
    display_name: str | None = None
    target_step_id: str | None = Field(
        default=None,
        description="The step a replace_step, remove_step or change_value row changes.",
    )
    count: int | None = Field(
        default=None,
        description="The count after joining the current result, as a tool returned it.",
    )


def follow_ups_event(rows: FollowUpRows) -> DataChunk:
    return DataChunk(
        type=FOLLOW_UPS_PART, data=rows.model_dump(by_alias=True, mode="json")
    )


def _row(
    stated: FollowUpRowIn,
    row_id: str,
    steps: dict[str, StrategyStep],
    site_id: str,
) -> FollowUpRow:
    target = stated.target_step_id
    if target is not None and target not in steps:
        raise ModelRetry(not_a_step(target, steps))
    slow = stated.search_name is not None and shows_no_count(
        site_id, stated.search_name
    )
    try:
        return FollowUpRow(
            **stated.model_dump(exclude={"count"}),
            id=row_id,
            count=None if slow else stated.count,
            target_revision=None if target is None else step_revision(steps, target),
        )
    except ValidationError as exc:
        raise ModelRetry(str(exc)) from exc


async def suggest_next_steps(
    ctx: RunContext[LeadDeps], rows: list[FollowUpRowIn], *, offer_finish: bool
) -> str:
    deps = ctx.deps
    session = deps.runtime.strategy_session
    graph = session.get_graph(None)
    steps = {} if graph is None else graph.steps
    store = deps.state.domain.follow_ups
    ids = store.ids_for(len(rows) + int(offer_finish))
    stored = [
        _row(stated, row_id, steps, session.site_id)
        for stated, row_id in zip(rows, ids, strict=False)
    ]
    if offer_finish:
        stored.append(FollowUpRow(id=ids[-1], label=FINISH_LABEL, kind="finish"))
    deps.state.domain.follow_ups = store.replaced_by(stored)
    emit_chunk(get_stream_writer(), follow_ups_event(deps.state.domain.follow_ups))
    return "Stored rows: " + "; ".join(f"{row.id}: {row.label}" for row in stored)
