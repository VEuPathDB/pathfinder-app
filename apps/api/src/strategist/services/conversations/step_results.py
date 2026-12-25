"""Read paginated step results for the workspace results table."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal
from uuid import UUID

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession
from veupathdb import strip_html_tags
from veupathdb.errors import ValidationError
from veupathdb.wdk import (
    WDKAttributeField,
    WDKRecordType,
    WDKSearch,
    WDKSortSpec,
    WDKStep,
    get_strategy_api,
)
from veupathdb_mcp.wdk import view_filters_for

from strategist.domain.strategy.session import NoResultStep
from strategist.persistence.repositories import ConversationRepository
from strategist.services.conversations.authz import get_owned_thread
from strategist.services.export.links import ResultAsk, result_link
from strategist.services.export.step_report import (
    report_attribute_fields,
    report_plan_for_resolved,
    report_row,
)
from strategist.services.record_pages import record_page_url
from strategist.services.strategies.result_list import result_list_url
from strategist.services.strategies.session_factory import (
    build_strategy_session,
    persisted_graph,
)

SortDirection = Literal["ASC", "DESC"]

DEFAULT_PAGE_LIMIT: Final = 50
MAX_PAGE_LIMIT: Final = 100


class StepResultColumn(CamelModel):
    model_config = ConfigDict(frozen=True)

    name: str
    display_name: str
    is_sortable: bool


class StepResultRow(CamelModel):
    model_config = ConfigDict(frozen=True)

    id: str
    url: str | None
    cells: dict[str, str | None]


class StepResultsQuery(CamelModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    step: int | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT)
    sort_by: str | None = None
    sort_dir: SortDirection = "ASC"


class StepResultsResponse(CamelModel):
    model_config = ConfigDict(frozen=True)

    wdk_step_id: int
    step_name: str
    record_class: str | None
    site_id: str
    total: int
    offset: int
    limit: int
    sort_by: str | None = None
    sort_dir: SortDirection | None = None
    columns: list[StepResultColumn]
    rows: list[StepResultRow]
    export_csv_url: str
    wdk_url: str | None = None


@dataclass(frozen=True, slots=True)
class ResolvedStep:
    conversation_id: UUID
    site_id: str
    wdk_strategy_id: int | None
    wdk_step_id: int
    step: WDKStep
    record_class: str
    record_type: WDKRecordType
    search: WDKSearch
    fields: list[WDKAttributeField]

    @property
    def step_name(self) -> str:
        return (
            self.step.custom_name
            or self.step.display_name
            or self.search.display_name
            or self.step.search_name
        )

    @property
    def wdk_url(self) -> str | None:
        if self.wdk_strategy_id is None:
            return None
        return result_list_url(self.site_id, self.wdk_strategy_id, self.wdk_step_id)


async def resolve_step(
    repo: ConversationRepository,
    conversation_id: UUID,
    user_id: UUID,
    requested_step: int | None,
) -> ResolvedStep:
    conversation, strategy = await get_owned_thread(repo, conversation_id, user_id)
    session = build_strategy_session(
        site_id=conversation.site_id,
        strategy_graph=persisted_graph(conversation, strategy),
    )
    resolved = session.result_step(requested_step)
    match resolved:
        case NoResultStep(title=title, detail=detail):
            raise ValidationError(title=title, detail=detail)
    api = get_strategy_api(conversation.site_id)
    step = await api.find_step(resolved)
    record_class = step.record_class_name or ""
    record_type = await api.get_record_type_info(record_class)
    search_resp = await api.client.get_search_details(
        record_class, step.search_name, expand_params=False
    )
    fields = report_attribute_fields(record_type, search_resp.search_data)
    return ResolvedStep(
        conversation_id=conversation.id,
        site_id=conversation.site_id,
        wdk_strategy_id=strategy.wdk_strategy_id,
        wdk_step_id=resolved,
        step=step,
        record_class=record_class,
        record_type=record_type,
        search=search_resp.search_data,
        fields=fields,
    )


def _cell_str(value: object) -> str | None:
    if value is None:
        return None
    text = strip_html_tags(str(value)).strip()
    return text or None


def record_link(site_id: str, record_class: str, record_id: str) -> str | None:
    if not record_class or not record_id:
        return None
    return record_page_url(site_id, record_class, record_id)


async def read_step_results(
    session: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
    query: StepResultsQuery,
) -> StepResultsResponse:
    resolved = await resolve_step(
        ConversationRepository(session), conversation_id, user_id, query.step
    )
    plan = report_plan_for_resolved(
        wdk_step_id=resolved.wdk_step_id,
        step=resolved.step,
        record_type=resolved.record_type,
        search=resolved.search,
    )
    field_by_name = {field.name: field for field in resolved.fields}

    sorting: list[WDKSortSpec] | None = None
    active_sort_by: str | None = None
    active_sort_dir: SortDirection | None = None
    if query.sort_by is not None:
        target = field_by_name.get(query.sort_by)
        if target is None:
            raise ValidationError(
                title="Unknown sort column",
                detail=f"Column {query.sort_by!r} is not available for this step.",
            )
        sorting = [WDKSortSpec(attribute_name=query.sort_by, direction=query.sort_dir)]
        active_sort_by = query.sort_by
        active_sort_dir = query.sort_dir

    answer = await get_strategy_api(resolved.site_id).get_step_records(
        resolved.wdk_step_id,
        attributes=list(plan.columns),
        pagination={"offset": query.offset, "numRecords": query.limit},
        sorting=sorting,
        view_filters=view_filters_for(resolved.record_class),
    )
    columns = [
        StepResultColumn(
            name=name,
            display_name=(
                field_by_name[name].display_name if name in field_by_name else name
            ),
            is_sortable=(
                field_by_name[name].is_sortable if name in field_by_name else False
            ),
        )
        for name in plan.columns
    ]
    rows: list[StepResultRow] = []
    id_col = plan.columns[0]
    for record in answer.records:
        raw = report_row(record, plan.columns)
        record_id = record.display_name
        cells = {col: _cell_str(raw.get(col)) for col in plan.columns}
        if not cells.get(id_col):
            cells[id_col] = record_id
        rows.append(
            StepResultRow(
                id=record_id,
                url=record_link(resolved.site_id, resolved.record_class, record_id),
                cells=cells,
            )
        )
    return StepResultsResponse(
        wdk_step_id=resolved.wdk_step_id,
        step_name=resolved.step_name,
        record_class=resolved.record_class or None,
        site_id=resolved.site_id,
        total=answer.meta.records_returned(),
        offset=query.offset,
        limit=query.limit,
        sort_by=active_sort_by,
        sort_dir=active_sort_dir,
        columns=columns,
        rows=rows,
        export_csv_url=result_link(
            resolved.conversation_id,
            ResultAsk(format="csv", step=resolved.wdk_step_id),
        ),
        wdk_url=resolved.wdk_url,
    )


__all__ = [
    "DEFAULT_PAGE_LIMIT",
    "MAX_PAGE_LIMIT",
    "ResolvedStep",
    "SortDirection",
    "StepResultColumn",
    "StepResultRow",
    "StepResultsQuery",
    "StepResultsResponse",
    "read_step_results",
    "record_link",
    "resolve_step",
]
