from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from veupathdb.domain.strategy import StepSettings
from veupathdb.model import CamelModel

from strategist.domain.strategy.build_outcome import StepPushFailure
from strategist.services.eda.analysis_document import AnalysisDocument
from strategist.services.strategies.sync import SyncResult

type StrategyRole = Literal["thread", "saved", "internal"]


class CommitTarget(CamelModel):
    model_config = ConfigDict(frozen=True)

    name: str
    description: str
    role: StrategyRole = "thread"
    copies: dict[str, StepSettings] = Field(default_factory=dict)
    datasets: dict[str, list[str]] = Field(default_factory=dict)
    stated: dict[str, frozenset[str]] = Field(default_factory=dict)
    vouched: frozenset[AnalysisDocument] = frozenset()


class CommittedTree(BaseModel):
    model_config = ConfigDict(frozen=True)

    pushed: list[str] = Field(default_factory=list)
    failures: list[StepPushFailure] = Field(default_factory=list)
    drafts: list[StepPushFailure] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    sync: SyncResult | None = None
    record_type: str | None = None
    held: dict[str, StepSettings] = Field(default_factory=dict)
    put: bool = False
    not_read: bool = False

    @property
    def not_on_the_site(self) -> list[StepPushFailure]:
        return [*self.drafts, *self.failures]

    @property
    def refused(self) -> dict[str, str]:
        return {f.step_id: f.error for f in self.not_on_the_site}


__all__ = ["CommitTarget", "CommittedTree", "StrategyRole"]
