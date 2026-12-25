from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, JsonValue, computed_field
from veupathdb import JSONObject, strip_html_tags
from veupathdb.errors import ValidationError
from veupathdb.wdk import (
    DownloadFormat,
    WDKAttributeField,
    WDKRecordInstance,
    WDKRecordType,
    WDKSearch,
    WDKStep,
    get_results_api,
    get_strategy_api,
)
from veupathdb_mcp.records import NameKind, UnknownNameError
from veupathdb_mcp.wdk import frozen_step_id, view_filters_for

from strategist.services.gene_sets.step_genes import extract_gene_id
from strategist.services.gene_sets.types import GeneSet

ReportFormat = Literal["csv", "tsv"]

MEDIA_TYPES: Final[dict[ReportFormat, str]] = {
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
}
_DOWNLOADS: Final[dict[ReportFormat, DownloadFormat]] = {"csv": "csv", "tsv": "tab"}
RESULT_ROWS_CAP: Final = 300
CELL_CHARS: Final = 200


class ReportPlan(CamelModel):
    model_config = ConfigDict(frozen=True)

    wdk_step_id: int
    record_class: str | None
    columns: tuple[str, ...]
    record_count: int | None


class StepReport(CamelModel):
    model_config = ConfigDict(frozen=True)

    url: str
    output_format: ReportFormat
    columns: tuple[str, ...]
    record_count: int | None


class StepRows(CamelModel):
    model_config = ConfigDict(frozen=True)

    wdk_step_id: int
    record_class: str | None
    columns: tuple[str, ...]
    rows: list[JSONObject]
    gene_ids: list[str] = Field(exclude=True)
    total: int

    @computed_field
    def complete(self) -> bool:
        return len(self.rows) >= self.total


def report_row(record: WDKRecordInstance, attributes: Sequence[str]) -> JSONObject:
    texts: JSONObject = {
        name: None
        if (text := record.attribute_text(name)) is None
        else strip_html_tags(text)
        for name in attributes
    }
    return {"id": record.display_name, **texts}


def report_attribute_fields(
    record_type: WDKRecordType, search: WDKSearch
) -> list[WDKAttributeField]:
    fields = [
        *record_type.attributes,
        *search.dynamic_attributes,
    ]
    return [field for field in fields if field.is_in_report]


def _report_columns(record_type: WDKRecordType, search: WDKSearch) -> list[str]:
    return [field.name for field in report_attribute_fields(record_type, search)]


def _asked(step: WDKStep, asked: Sequence[str], offered: list[str]) -> list[str]:
    for name in asked:
        if name not in offered:
            where = f"The {step.record_class_name} report of step {step.id}"
            raise UnknownNameError(NameKind.COLUMN, name, offered, where)
    return list(asked)


def report_plan_for_resolved(
    *,
    wdk_step_id: int,
    step: WDKStep,
    record_type: WDKRecordType,
    search: WDKSearch,
    columns: Sequence[str] = (),
) -> ReportPlan:
    shown = _asked(step, columns, _report_columns(record_type, search))
    shown = (
        shown or step.display_preferences.column_selection or search.default_attributes
    )
    record_id = record_type.record_id_attribute_name
    return ReportPlan(
        wdk_step_id=wdk_step_id,
        record_class=step.record_class_name,
        columns=(record_id, *(name for name in shown if name != record_id)),
        record_count=step.estimated_size,
    )


async def plan_step_report(
    site_id: str, wdk_step_id: int, columns: Sequence[str] = ()
) -> ReportPlan:
    api = get_strategy_api(site_id)
    step = await api.find_step(wdk_step_id)
    record_class = step.record_class_name or ""
    record_type = await api.get_record_type_info(record_class)
    search = await api.client.get_search_details(
        record_class, step.search_name, expand_params=False
    )
    return report_plan_for_resolved(
        wdk_step_id=wdk_step_id,
        step=step,
        record_type=record_type,
        search=search.search_data,
        columns=columns,
    )


async def export_step_report(
    site_id: str,
    wdk_step_id: int,
    *,
    output_format: ReportFormat,
    columns: Sequence[str] = (),
) -> StepReport:
    plan = await plan_step_report(site_id, wdk_step_id, columns)
    url = await get_results_api(site_id).get_download_url(
        wdk_step_id,
        output_format=_DOWNLOADS[output_format],
        attributes=list(plan.columns),
        view_filters=view_filters_for(plan.record_class),
    )
    return StepReport(
        url=url,
        output_format=output_format,
        columns=plan.columns,
        record_count=plan.record_count,
    )


def _cut(cell: JsonValue) -> JsonValue:
    match cell:
        case str() if len(cell) > CELL_CHARS:
            return (
                f"{cell[:CELL_CHARS]} [cut at {CELL_CHARS} of {len(cell)} characters]"
            )
        case _:
            return cell


async def read_step_rows(
    site_id: str, wdk_step_id: int, columns: Sequence[str] = ()
) -> StepRows:
    plan = await plan_step_report(site_id, wdk_step_id, columns)
    answer = await get_strategy_api(site_id).get_step_records(
        wdk_step_id,
        attributes=list(plan.columns),
        pagination={"offset": 0, "numRecords": RESULT_ROWS_CAP},
        view_filters=view_filters_for(plan.record_class),
    )
    return StepRows(
        wdk_step_id=wdk_step_id,
        record_class=plan.record_class,
        columns=plan.columns[1:],
        rows=[
            {name: _cut(cell) for name, cell in report_row(r, plan.columns[1:]).items()}
            for r in answer.records
        ],
        gene_ids=[g for r in answer.records if (g := extract_gene_id(r))],
        total=answer.meta.records_returned(),
    )


async def gene_set_step(gene_set: GeneSet) -> int:
    step = await frozen_step_id(gene_set.site_id, gene_set.gene_ids)
    if step is None:
        raise ValidationError(
            title="gene set holds no genes",
            detail=f"the gene set {gene_set.name} holds no genes to report",
        )
    return step


async def export_gene_set_report(
    gene_set: GeneSet, *, output_format: ReportFormat, columns: Sequence[str] = ()
) -> StepReport:
    return await export_step_report(
        gene_set.site_id,
        await gene_set_step(gene_set),
        output_format=output_format,
        columns=columns,
    )


__all__ = [
    "CELL_CHARS",
    "MEDIA_TYPES",
    "RESULT_ROWS_CAP",
    "ReportFormat",
    "ReportPlan",
    "StepReport",
    "StepRows",
    "export_gene_set_report",
    "export_step_report",
    "gene_set_step",
    "plan_step_report",
    "read_step_rows",
    "report_attribute_fields",
    "report_row",
]
