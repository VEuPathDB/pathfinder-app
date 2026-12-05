from __future__ import annotations

from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field, JsonValue
from veupathdb.domain.strategy import CombineOp

from strategist.domain.strategy.combine_words import combine_words


class SketchNode(CamelModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["leaf", "combine"]
    candidate_id: str | None = None
    operator: CombineOp | None = Field(default=None, exclude=True)
    inputs: list[SketchNode] = Field(default_factory=list)

    @computed
    def words(self) -> str | None:
        return None if self.operator is None else combine_words(self.operator)


class _SketchRow(CamelModel):
    model_config = ConfigDict(extra="allow")

    tree: SketchNode | None = None


def sketch_row(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return _SketchRow.model_validate(data).model_dump(
        by_alias=True, mode="json", exclude_unset=True
    )


__all__ = ["SketchNode", "sketch_row"]
