from __future__ import annotations

from urllib.parse import urlencode
from uuid import UUID

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

from strategist.platform.config import BASE_PATH
from strategist.services.export.step_report import ReportFormat

_API = f"{BASE_PATH}/api/v1"


class FileAsk(CamelModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format: ReportFormat = "csv"
    columns: list[str] = Field(default_factory=list)

    def _pairs(self) -> list[tuple[str, str]]:
        return [("format", self.format)]

    def query(self) -> str:
        named = [("columns", column) for column in self.columns]
        return urlencode([*self._pairs(), *named])


class ResultAsk(FileAsk):
    step: int | None = None

    def _pairs(self) -> list[tuple[str, str]]:
        step = [] if self.step is None else [("step", str(self.step))]
        return [*super()._pairs(), *step]


def result_link(conversation_id: UUID, ask: ResultAsk) -> str:
    return f"{_API}/exports/conversations/{conversation_id}/result?{ask.query()}"


def gene_set_link(gene_set_id: str, ask: FileAsk) -> str:
    return f"{_API}/gene-sets/{gene_set_id}/file?{ask.query()}"


__all__ = ["FileAsk", "ResultAsk", "gene_set_link", "result_link"]
