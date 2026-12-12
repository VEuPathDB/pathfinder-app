from __future__ import annotations

from typing import Annotated, Final, Literal

from assistant_core.graph.emit import emit_chunk
from assistant_core.graph.tool_summary import count_noun, with_summary
from assistant_core.platform.pydantic_base import CamelModel
from langgraph.config import get_stream_writer
from pydantic import Field, JsonValue, TypeAdapter, ValidationError
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.messages import ToolReturn
from pydantic_ai.ui.vercel_ai.response_types import DataChunk
from veupathdb.domain.parameters import MultiPickValue, ParamValue
from veupathdb.domain.strategy import CombineOp, StrategyStep
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.row_counts import measured_counts
from strategist.ai.tools.standalone._analysis_searches import (
    analysis_searches_placed,
)
from strategist.ai.tools.standalone.search_reads import unlisted_search
from strategist.ai.tools.standalone.stated_typing import typed_values
from strategist.domain.follow_ups import (
    FINISH_LABEL,
    FOLLOW_UPS_PART,
    FollowUpRow,
    FollowUpRows,
    Question,
    RowOffer,
    ValueWords,
    change_words,
    value_words,
)
from strategist.domain.strategy.combine_naming import step_label
from strategist.domain.strategy.operational_spec import BoundValue
from strategist.domain.strategy.revision import step_revision
from strategist.domain.strategy.session import not_a_step
from strategist.domain.strategy.value_binding import bind_values
from strategist.domain.strategy.value_label import term_labels
from strategist.domain.unread import Unread
from strategist.platform.errors import SiteUnavailableError
from strategist.services.eda.analysis_kinds import refuse_an_analysis_search
from strategist.services.strategies.record_classes import search_record_types
from strategist.services.strategies.sheet_params import SearchSheet, search_sheet


class FollowUpRowIn(CamelModel):
    label: str = Field(
        description=(
            "The words under the reply, in the researcher's terms: what the row does "
            'to the result. An add_step row joined by INTERSECT starts "Keep those", '
            'by UNION "Add", by MINUS "Remove those". For a replace_step, remove_step '
            "or change_value row, code shows the exact change beside the label."
        )
    )
    kind: Literal["add_step", "replace_step", "remove_step", "change_value"]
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
    step_name: str | None = Field(
        default=None,
        description=(
            "The name a change_value row gives its step, when the step's name would "
            "no longer describe the values it holds after the change."
        ),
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


async def _refuse_an_analysis_search(site_id: str, search_name: str) -> None:
    listed = await search_record_types(site_id, [search_name])
    with analysis_searches_placed():
        await refuse_an_analysis_search(
            site_id, [(record_type, name) for name, record_type in listed.items()]
        )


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
    graph = ctx.deps.runtime.strategy_session.get_graph(None)
    record_type = None if graph is None else graph.record_type
    sheet = await search_sheet(
        about.site_id, search_name, {**held, **values}, record_type
    )
    match sheet:
        case SearchSheet():
            await _refuse_an_analysis_search(about.site_id, search_name)
            return sheet, bind_values(values, "chosen", sheet.parameters, row.label)
        case Unread(reason=reason):
            raise SiteUnavailableError(about.site_id, reason)
        case None:
            raise await unlisted_search(ctx, search_name, row.label, record_type)


_TERMS: Final = TypeAdapter(list[str])


def _terms(stated: JsonValue) -> list[str]:
    match stated:
        case str() as term:
            return [term]
        case _:
            return _TERMS.validate_python(stated)


def _shown(
    sheet: SearchSheet, name: str, bound: BoundValue, stated: JsonValue
) -> BoundValue:
    info = next((i for i in sheet.parameters if i.name == name), None)
    match bound.value, info:
        case MultiPickValue(), ParameterInfo():
            pick = MultiPickValue(values=_terms(stated))
            labelled = term_labels(pick, info, sheet.parameters)
            if len(labelled) != len(pick.values):
                return bound
            return bind_values({name: pick}, bound.source, sheet.parameters)[name]
        case _:
            return bound


def _stated_words(
    sheet: SearchSheet, bound: dict[str, BoundValue], stated: FollowUpRowIn
) -> list[ValueWords]:
    return value_words(
        {
            name: _shown(sheet, name, bound[name], value)
            for name, value in stated.parameters.items()
        }
    )


async def _row_words(
    ctx: RunContext[LeadDeps], stated: FollowUpRowIn, step: StrategyStep | None
) -> str | None:
    search_name = stated.search_name
    match stated.kind, step:
        case "add_step", _ if search_name is not None:
            await _bound(ctx, stated, search_name, {})
            return None
        case "remove_step", StrategyStep():
            return change_words("remove_step", target=step_label(step))
        case "replace_step", StrategyStep() if search_name is not None:
            sheet, bound = await _bound(ctx, stated, search_name, {})
            return change_words(
                "replace_step",
                target=step_label(step),
                search=sheet.display_name,
                values=_stated_words(sheet, bound, stated),
            )
        case "change_value", StrategyStep(search_name=str(held_search)):
            sheet, bound = await _bound(ctx, stated, held_search, step.parameters)
            return change_words(
                "change_value",
                target=step_label(step),
                values=_stated_words(sheet, bound, stated),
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
    words = await _row_words(ctx, stated, step)
    try:
        return FollowUpRow(
            **stated.model_dump(),
            id=row_id,
            action_words=words,
            target_revision=None if target is None else step_revision(steps, target),
        )
    except ValidationError as exc:
        raise ModelRetry(str(exc)) from exc


def _offer(built: list[FollowUpRow], questions: list[Question]) -> RowOffer:
    try:
        return RowOffer(built=tuple(built), questions=tuple(questions))
    except ValidationError as exc:
        raise ModelRetry(str(exc)) from exc


NO_STRATEGY_TO_CHANGE: Final = (
    "The conversation holds no strategy, so a change row has nothing to change. "
    "Offer questions only."
)
_EMPTY_OFFER: Final = "Offer at least one strategy change, finish option, or question."


async def suggest_next_steps(
    ctx: RunContext[LeadDeps],
    changes: Annotated[
        list[FollowUpRowIn],
        Field(max_length=2, description="One or two changes to this strategy."),
    ],
    questions: Annotated[
        list[Question] | None,
        Field(
            max_length=2,
            description=(
                "Optional zero to two researcher-voiced follow-up prompts; "
                "omit to let post-reply follow-up generation supply them."
            ),
        ),
    ] = None,
    *,
    offer_finish: bool,
) -> ToolReturn[str]:
    deps = ctx.deps
    session = deps.runtime.strategy_session
    graph = session.get_graph(None)
    steps = {} if graph is None else graph.steps
    asked = list(questions or ())
    if not changes and not asked and not offer_finish:
        raise ModelRetry(_EMPTY_OFFER)
    if changes and not steps:
        raise ModelRetry(NO_STRATEGY_TO_CHANGE)
    store = deps.state.domain.follow_ups
    ids = store.ids_for(len(changes) + int(offer_finish))
    stated_rows = [
        await _row(ctx, stated, row_id, steps)
        for stated, row_id in zip(changes, ids, strict=False)
    ]
    finish = (
        [FollowUpRow(id=ids[-1], label=FINISH_LABEL, kind="finish")]
        if offer_finish
        else []
    )
    _offer([*stated_rows, *finish], asked)
    counts = await measured_counts(ctx, stated_rows, graph)
    counted = [
        row.model_copy(update={"count": count})
        for row, count in zip(stated_rows, counts, strict=True)
    ]
    deps.state.domain.follow_ups = store.offered(_offer([*counted, *finish], asked))
    deps.state.turn_markers.rows_offered = True
    stored = deps.state.domain.follow_ups.rows
    emit_chunk(get_stream_writer(), follow_ups_event(deps.state.domain.follow_ups))
    return with_summary(
        "Stored rows: " + "; ".join(f"{row.id}: {row.label}" for row in stored),
        action="Offered next steps",
        result=count_noun(len(stored), "next step"),
        ctx=ctx,
    )
