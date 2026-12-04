"""The step-result tools' own result shape, and the step id each one takes."""

from __future__ import annotations

from typing import Annotated

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import Field

from strategist.domain.column_fit import ColumnFit
from strategist.domain.expression_fit import ExpressionFit


class StepColumns(CamelModel):
    """The columns of one search step, each read over the whole step."""

    wdk_step_id: int
    fits: list[ColumnFit] = Field(default_factory=list)
    # What to read instead when no column shows a value the step binds.
    note: str = ""
    expression_fit: ExpressionFit | None = None


MAX_SAMPLE_LIMIT = 100
WdkStepId = Annotated[int, Field(gt=0)]
