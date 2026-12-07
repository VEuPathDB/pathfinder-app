from __future__ import annotations

from collections.abc import Iterable, Mapping

from pydantic import ConfigDict, ValidationError, field_validator
from veupathdb.domain.parameters import ParamValue, to_wire
from veupathdb.domain.strategy import StrategyStepNode
from veupathdb.eda import EdaNewAnalysis
from veupathdb.model import CamelModel
from veupathdb_mcp.catalog import EDA_ANALYSIS_SPEC_PARAM

from strategist.services.eda.authoring import EmptyAnalysisError, serialize_spec


class AnalysisDocument(CamelModel):
    model_config = ConfigDict(frozen=True)

    canonical: str

    @field_validator("canonical")
    @classmethod
    def _parsed(cls, written: str) -> str:
        try:
            return serialize_spec(EdaNewAnalysis.model_validate_json(written))
        except ValidationError, EmptyAnalysisError:
            return written


def analysis_document(parameters: Mapping[str, ParamValue]) -> AnalysisDocument | None:
    if EDA_ANALYSIS_SPEC_PARAM not in parameters:
        return None
    match to_wire(parameters[EDA_ANALYSIS_SPEC_PARAM]):
        case str() as spec if spec:
            return AnalysisDocument(canonical=spec)
        case _:
            return None


def analysis_documents(
    nodes: Iterable[StrategyStepNode],
) -> frozenset[AnalysisDocument]:
    return frozenset(
        spec
        for node in nodes
        if (spec := analysis_document(node.parameters)) is not None
    )


__all__ = ["AnalysisDocument", "analysis_document", "analysis_documents"]
