from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.errors import ValidationError
from veupathdb.wdk import (
    WDKRecordType,
    WDKSearch,
    WDKStep,
    get_results_api,
    get_site,
    get_strategy_api,
)
from veupathdb_mcp.records import NameKind, UnknownNameError
from veupathdb_mcp.wdk import frozen_step_id

from strategist.services.gene_sets.types import GeneSet

ReportFormat = Literal["csv", "tsv"]

TABULAR_REPORTER: Final = "attributesTabular"
MEDIA_TYPES: Final[dict[ReportFormat, str]] = {
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
}
_ATTACHMENT_TYPES: Final[dict[ReportFormat, str]] = {"csv": "csv", "tsv": "text"}


class ReportPlan(CamelModel):
    model_config = ConfigDict(frozen=True)

    wdk_step_id: int
    columns: tuple[str, ...]
    record_count: int | None


class StepReport(CamelModel):
    model_config = ConfigDict(frozen=True)

    url: str
    output_format: ReportFormat
    columns: tuple[str, ...]
    record_count: int | None


def _report_columns(record_type: WDKRecordType, search: WDKSearch) -> list[str]:
    fields = [
        *(record_type.attributes or (record_type.attributes_map or {}).values()),
        *search.dynamic_attributes,
    ]
    return [field.name for field in fields if field.is_in_report]


def _asked(step: WDKStep, asked: Sequence[str], offered: list[str]) -> list[str]:
    for name in asked:
        if name not in offered:
            where = f"The {step.record_class_name} report of step {step.id}"
            raise UnknownNameError(NameKind.COLUMN, name, offered, where)
    return list(asked)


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
    shown = _asked(step, columns, _report_columns(record_type, search.search_data))
    shown = (
        shown
        or step.display_preferences.column_selection
        or search.search_data.default_attributes
    )
    record_id = record_type.record_id_attribute_name
    return ReportPlan(
        wdk_step_id=wdk_step_id,
        columns=(record_id, *(name for name in shown if name != record_id)),
        record_count=step.estimated_size,
    )


async def export_step_report(
    site_id: str,
    wdk_step_id: int,
    *,
    output_format: ReportFormat,
    columns: Sequence[str] = (),
) -> StepReport:
    plan = await plan_step_report(site_id, wdk_step_id, columns)
    created = await get_results_api(site_id).create_temporary_result(
        step_id=wdk_step_id,
        reporter=TABULAR_REPORTER,
        format_config={
            "attributes": list(plan.columns),
            "includeHeader": True,
            "attachmentType": _ATTACHMENT_TYPES[output_format],
        },
    )
    return StepReport(
        url=f"{get_site(site_id).service_url}/temporary-results/{created.id}",
        output_format=output_format,
        columns=plan.columns,
        record_count=plan.record_count,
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
    "MEDIA_TYPES",
    "TABULAR_REPORTER",
    "ReportFormat",
    "ReportPlan",
    "StepReport",
    "export_gene_set_report",
    "export_step_report",
    "gene_set_step",
    "plan_step_report",
]
