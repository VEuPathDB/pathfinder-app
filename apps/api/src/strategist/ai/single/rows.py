from __future__ import annotations

from typing import Literal

from assistant_core.graph.emit import emit_chunk
from assistant_core.platform.pydantic_base import CamelModel
from langgraph.config import get_stream_writer
from pydantic import Field, JsonValue, ValidationError
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.parameters import ParamValue
from veupathdb.domain.strategy import CombineOp, StrategyStep

from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.single.row_counts import measured_counts
from strategist.ai.tools.standalone.stated_typing import typed_values
from strategist.domain.follow_ups import (
    FINISH_LABEL,
    FOLLOW_UPS_PART,
    FollowUpRow,
    FollowUpRows,
    ValueWords,
    change_words,
    value_words,
)
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import not_a_step
from strategist.services.strategies.sheet_params import search_sheet


class FollowUpRowIn(CamelModel):
    label: str = Field(
        description=(
            'The words under the reply. An add_step row joined by INTERSECT starts "Keep '
            'those", by UNION "Add", by MINUS "Remove those". A remove_step row starts '
            '"Drop <step>", a replace_step row "Replace <step> with <new step>", and a '
            'change_value row "Set <parameter> to <value> in <step>", with <step> the '
            "target step's name."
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


def follow_ups_event(rows: FollowUpRows) -> DataChunk:
    return DataChunk(
        type=FOLLOW_UPS_PART, data=rows.model_dump(by_alias=True, mode="json")
    )


def _target(
    stated: FollowUpRowIn, steps: dict[str, StrategyStep]
) -> StrategyStep | None:
    target = stated.target_step_id
    if target is None:
        return None
    if target not in steps:
        raise ModelRetry(not_a_step(target, steps))
    return steps[target]


async def _value_words(
    ctx: RunContext[LeadDeps],
    search_name: str,
    stated: dict[str, JsonValue],
    held: dict[str, ParamValue],
) -> tuple[str, list[ValueWords]]:
    about = ctx.deps.resolving()
    values = await typed_values(about, search_name, stated, bound=held)
    sheet = await search_sheet(about.site_id, search_name)
    if sheet is None:
        msg = f"{about.site_id} lists no search {search_name}."
        raise ModelRetry(msg)
    read = {name: values[name] for name in stated if name in values}
    return sheet.display_name, value_words(read, sheet.parameters)


async def _action_words(
    ctx: RunContext[LeadDeps], stated: FollowUpRowIn, step: StrategyStep | None
) -> str | None:
    search_name = stated.search_name
    match stated.kind, step:
        case "add_step", _ if search_name is not None:
            await typed_values(ctx.deps.resolving(), search_name, stated.parameters)
            return None
        case "remove_step", StrategyStep():
            return change_words("remove_step", target=step.display_label)
        case "replace_step", StrategyStep() if search_name is not None:
            search, values = await _value_words(ctx, search_name, stated.parameters, {})
            return change_words(
                "replace_step", target=step.display_label, search=search, values=values
            )
        case "change_value", StrategyStep(search_name=str(held_search)):
            _, values = await _value_words(
                ctx, held_search, stated.parameters, step.parameters
            )
            return change_words(
                "change_value", target=step.display_label, values=values
            )
        case _:
            return None


async def _row(
    ctx: RunContext[LeadDeps],
    stated: FollowUpRowIn,
    row_id: str,
    steps: dict[str, StrategyStep],
) -> FollowUpRow:
    step = _target(stated, steps)
    target = stated.target_step_id
    words = await _action_words(ctx, stated, step)
    try:
        return FollowUpRow(
            **stated.model_dump(),
            id=row_id,
            action_words=words,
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
    stated_rows = [
        await _row(ctx, stated, row_id, steps)
        for stated, row_id in zip(rows, ids, strict=False)
    ]
    counts = await measured_counts(ctx, stated_rows, graph)
    stored = [
        row.model_copy(update={"count": count})
        for row, count in zip(stated_rows, counts, strict=True)
    ]
    if offer_finish:
        stored.append(FollowUpRow(id=ids[-1], label=FINISH_LABEL, kind="finish"))
    deps.state.domain.follow_ups = store.replaced_by(stored)
    emit_chunk(get_stream_writer(), follow_ups_event(deps.state.domain.follow_ups))
    return "Stored rows: " + "; ".join(f"{row.id}: {row.label}" for row in stored)
