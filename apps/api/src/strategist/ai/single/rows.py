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
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import not_a_step
from strategist.domain.strategy.step_naming import bound_title
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.unread import Unread
from strategist.platform.errors import SiteUnavailableError
from strategist.services.strategies.sheet_params import SearchSheet, search_sheet


class FollowUpRowIn(CamelModel):
    label: str = Field(
        description=(
            'The words under the reply. An add_step row joined by INTERSECT starts "Keep '
            'those", by UNION "Add", by MINUS "Remove those". A remove_step row starts '
            '"Drop <step>", a replace_step row "Replace <step> with <search> '
            '(<parameter>: <value>, ...)", and a change_value row "Set <parameter> to '
            "<value>, ... in <step>\". <step> is the target step's name, <search> the "
            "site's name for the search, and each <parameter> and <value> the names the "
            "site shows for them."
        )
    )
    kind: Literal["add_step", "replace_step", "remove_step", "change_value", "other"]
    search_name: str | None = None
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    operator: CombineOp | None = Field(
        default=None,
        description="How an add_step row joins the current result.",
    )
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


async def _sheet(
    ctx: RunContext[LeadDeps], search_name: str, values: dict[str, ParamValue]
) -> SearchSheet:
    about = ctx.deps.resolving()
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    record_type = None if graph is None else graph.record_type
    sheet = await search_sheet(about.site_id, search_name, values, record_type)
    match sheet:
        case SearchSheet():
            return sheet
        case Unread(reason=reason):
            raise SiteUnavailableError(about.site_id, reason)
        case None:
            msg = f"{about.site_id} lists no search {search_name}."
            raise ModelRetry(msg)


async def _bound(
    ctx: RunContext[LeadDeps],
    row: FollowUpRowIn,
    search_name: str,
    held: dict[str, ParamValue],
) -> tuple[SearchSheet, dict[str, BoundValue]]:
    about = ctx.deps.resolving()
    values = await typed_values(about, search_name, row.parameters, bound=held)
    dropped = [name for name in row.parameters if name not in values]
    if dropped:
        msg = (
            f"The site read no value for {', '.join(dropped)} on {search_name}. "
            "Nothing was stored."
        )
        raise ModelRetry(msg)
    sheet = await _sheet(ctx, search_name, {**held, **values})
    return sheet, bind_values(values, "chosen", sheet.parameters, row.label)


def _stated_words(
    bound: dict[str, BoundValue], stated: FollowUpRowIn
) -> list[ValueWords]:
    return value_words({name: bound[name] for name in stated.parameters})


def _step_name(sheet: SearchSheet, bound: dict[str, BoundValue]) -> str:
    return bound_title(
        sheet.display_name,
        bound,
        radio_pairs=sheet.radio_pairs,
        organism_param=sheet.organism_param,
    ).name


async def _target_name(ctx: RunContext[LeadDeps], step: StrategyStep) -> str:
    match step:
        case StrategyStep(display_name=None, operator=None, search_name=str(search)):
            sheet = await _sheet(ctx, search, step.parameters)
            return _step_name(
                sheet, bind_values(step.parameters, "held", sheet.parameters)
            )
        case _:
            return step.display_label


async def _row_words(
    ctx: RunContext[LeadDeps], stated: FollowUpRowIn, step: StrategyStep | None
) -> tuple[str | None, str | None]:
    search_name = stated.search_name
    match stated.kind, step:
        case "add_step", _ if search_name is not None:
            sheet, bound = await _bound(ctx, stated, search_name, {})
            return None, _step_name(sheet, bound)
        case "remove_step", StrategyStep():
            target = await _target_name(ctx, step)
            return change_words("remove_step", target=target), None
        case "replace_step", StrategyStep() if search_name is not None:
            sheet, bound = await _bound(ctx, stated, search_name, {})
            words = change_words(
                "replace_step",
                target=await _target_name(ctx, step),
                search=sheet.display_name,
                values=_stated_words(bound, stated),
            )
            return words, _step_name(sheet, bound)
        case "change_value", StrategyStep(search_name=str(held_search)):
            _, bound = await _bound(ctx, stated, held_search, step.parameters)
            words = change_words(
                "change_value",
                target=await _target_name(ctx, step),
                values=_stated_words(bound, stated),
            )
            return words, None
        case _:
            return None, None


async def _row(
    ctx: RunContext[LeadDeps],
    stated: FollowUpRowIn,
    row_id: str,
    steps: dict[str, StrategyStep],
) -> FollowUpRow:
    step = _target(stated, steps)
    target = stated.target_step_id
    words, name = await _row_words(ctx, stated, step)
    try:
        return FollowUpRow(
            **stated.model_dump(),
            id=row_id,
            action_words=words,
            display_name=name,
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
