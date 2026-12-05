from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict
from veupathdb.wdk import (
    WDKRecordType,
    WDKSearch,
    WDKStep,
    get_results_api,
    get_site,
    get_strategy_api,
)
from veupathdb_mcp.records import NameKind, UnknownNameError

ReportFormat = Literal["csv", "tsv"]

TABULAR_REPORTER: Final = "attributesTabular"
TEMPORARY_RESULT_SECONDS: Final = 3600
MEDIA_TYPES: Final[dict[ReportFormat, str]] = {
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
}
_ATTACHMENT_TYPES: Final[dict[ReportFormat, str]] = {"csv": "csv", "tsv": "text"}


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


async def export_step_report(
    site_id: str,
    wdk_step_id: int,
    *,
    output_format: ReportFormat,
    columns: Sequence[str] = (),
) -> StepReport:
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
    attributes = (record_id, *(name for name in shown if name != record_id))
    created = await get_results_api(site_id).create_temporary_result(
        step_id=wdk_step_id,
        reporter=TABULAR_REPORTER,
        format_config={
            "attributes": list(attributes),
            "includeHeader": True,
            "attachmentType": _ATTACHMENT_TYPES[output_format],
        },
    )
    return StepReport(
        url=f"{get_site(site_id).service_url}/temporary-results/{created.id}",
        output_format=output_format,
        columns=attributes,
        record_count=step.estimated_size,
    )


__all__ = [
    "MEDIA_TYPES",
    "TABULAR_REPORTER",
    "TEMPORARY_RESULT_SECONDS",
    "ReportFormat",
    "StepReport",
    "export_step_report",
]
