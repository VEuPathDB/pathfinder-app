from __future__ import annotations

from assistant_core.platform.pydantic_base import CamelModel

from strategist.services.export.step_report import ReportFormat


class ExportedFile(CamelModel):
    download_url: str
    format: ReportFormat
    columns: list[str]
    record_count: int | None
    expires_in_seconds: int
