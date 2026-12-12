"""Every strategy tool reads a stated value by its parameter's rule."""

from __future__ import annotations

import pytest
from pydantic import JsonValue, TypeAdapter
from pydantic_ai import ModelRetry, Tool
from veupathdb.domain.parameters import (
    FilterValue,
    MultiPickValue,
    NumberRange,
    ParamValue,
    StringValue,
)
from veupathdb.domain.strategy import StrategyStepNode, walk
from veupathdb.wdk import WDKParameter

from strategist.ai.tools.standalone import (
    strategy,
    strategy_edits,
)
from strategist.ai.tools.standalone.strategy import build_strategy
from strategist.ai.tools.standalone.strategy_edits import update_leaf_params
from strategist.domain.strategy.operations import GraphOperation
from strategist.domain.strategy.session import StrategyGraph, StrategySession
from strategist.services.strategies.commit import CommitResult
from strategist.tests._support.record_classes import recorded_searches
from strategist.tests._support.recorded_searches import serve_stated_reads
from strategist.tests.unit.ai.tools._strategy_edit_stubs import ctx, seed
from strategist.tests.unit.ai.tools.conftest import agent_run_context

_PF = "Plasmodium falciparum 3D7"
_VARIANTS = "GenesByVariantCharacteristics"
_TREE: TypeAdapter[JsonValue] = TypeAdapter(JsonValue)
_DECLARATION: TypeAdapter[WDKParameter] = TypeAdapter(WDKParameter)
CAPTURED = "captured"
COUNTED = "counted"
READ = "read"
_AT_LEAST_SIX: JsonValue = [{"field": "total_variants", "value": {"min": 6}}]


@pytest.fixture
def stated_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    serve_stated_reads(monkeypatch, list(recorded_searches().values()))


def _leaf(step_id: str, search_name: str) -> StrategyStepNode:
    return StrategyStepNode(id=step_id, search_name=search_name)


def _committed_ops(monkeypatch: pytest.MonkeyPatch) -> list[GraphOperation]:
    ops: list[GraphOperation] = []

    async def _commit(*, deps: object, op: GraphOperation) -> CommitResult:
        del deps
        ops.append(op)
        return CommitResult(description="applied")

    monkeypatch.setattr(strategy_edits, "apply_and_commit", _commit)
    return ops


class TestAnEditReadsNativeValues:
    async def test_a_list_for_a_multi_pick_commits_its_terms(
        self, monkeypatch: pytest.MonkeyPatch, stated_reads: None
    ) -> None:
        ops = _committed_ops(monkeypatch)
        run = ctx(seed(_leaf("step_t", "GenesByTaxon"), {}))

        await update_leaf_params(run, "step_t", {"organism": [_PF]})

        assert [op.model_dump() for op in ops] == [
            {
                "kind": "updateStepParams",
                "step_id": "step_t",
                "parameters": {"organism": MultiPickValue(values=[_PF]).model_dump()},
            }
        ]

    async def test_the_typed_wrapper_is_refused_and_nothing_is_committed(
        self, monkeypatch: pytest.MonkeyPatch, stated_reads: None
    ) -> None:
        ops = _committed_ops(monkeypatch)
        run = ctx(seed(_leaf("step_t", "GenesByTaxon"), {}))
        wrapped: JsonValue = {"type": "multi-pick-vocabulary", "values": [_PF]}

        with pytest.raises(ModelRetry, match="organism takes a list") as refused:
            await update_leaf_params(run, "step_t", {"organism": wrapped})

        assert "GenesByTaxon" in refused.value.message
        assert ops == []

    async def test_a_name_the_search_lacks_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, stated_reads: None
    ) -> None:
        ops = _committed_ops(monkeypatch)
        run = ctx(seed(_leaf("step_t", "GenesByTaxon"), {}))

        with pytest.raises(ModelRetry, match="organisms"):
            await update_leaf_params(run, "step_t", {"organisms": [_PF]})

        assert ops == []

    async def test_an_edit_writes_a_number_as_the_site_reads_it(
        self, monkeypatch: pytest.MonkeyPatch, stated_reads: None
    ) -> None:
        ops = _committed_ops(monkeypatch)
        run = ctx(seed(_leaf("step_s", "GenesByNgsSnps"), {}))

        await update_leaf_params(run, "step_s", {"MinPercentMinorAlleles": 5.0})

        assert [op.model_dump() for op in ops] == [
            {
                "kind": "updateStepParams",
                "step_id": "step_s",
                "parameters": {
                    "MinPercentMinorAlleles": StringValue(value="5").model_dump()
                },
            }
        ]


_STATED_TREE = """{
  "operator": "INTERSECT",
  "display_name": "Membrane proteins with many variants",
  "primary_input": {
    "operator": "UNION",
    "display_name": "Membrane-associated genes",
    "primary_input": {
      "search_name": "GenesByTransmembraneDomains",
      "parameters": {"organism": ["Plasmodium falciparum 3D7"], "min_tm": 2},
      "display_name": "TM-domain genes"
    },
    "secondary_input": {
      "search_name": "GenesWithSignalPeptide",
      "parameters": {"organism": ["Plasmodium falciparum 3D7"]},
      "display_name": "Signal-peptide genes"
    }
  },
  "secondary_input": {
    "search_name": "GenesByVariantCharacteristics",
    "parameters": {
      "organism_select_none": ["Plasmodium falciparum 3D7"],
      "gene_variant_stats": [{"field": "total_variants", "value": {"min": 6}}]
    },
    "display_name": "Six variants or more"
  }
}"""


def _built(monkeypatch: pytest.MonkeyPatch) -> list[StrategyStepNode]:
    roots: list[StrategyStepNode] = []

    async def _build(
        *, deps: object, root: StrategyStepNode, description: object
    ) -> object:
        del deps, description
        roots.append(root)
        raise ModelRetry(CAPTURED)

    monkeypatch.setattr(strategy, "build_the_tree", _build)
    return roots


def _values_of(root: StrategyStepNode) -> dict[str, dict[str, ParamValue]]:
    return {n.search_name: n.parameters for n in walk(root) if n.parameters}


class TestATreeReadsNativeValues:
    async def test_a_stated_tree_builds_with_each_value_read(
        self, monkeypatch: pytest.MonkeyPatch, stated_reads: None
    ) -> None:
        roots = _built(monkeypatch)
        session = StrategySession(site_id="plasmodb")
        session.add_graph(StrategyGraph("g1", "g", "plasmodb"))
        run = agent_run_context(strategy_session=session)
        args = Tool(build_strategy).function_schema.validator.validate_python(
            {"root": _TREE.validate_json(_STATED_TREE)}
        )

        with pytest.raises(ModelRetry, match="captured"):
            await build_strategy(run, **args)

        values = _values_of(roots[0])
        [clause] = FilterValue.model_validate(
            values[_VARIANTS]["gene_variant_stats"].model_dump()
        ).filters
        assert values["GenesByTransmembraneDomains"]["min_tm"] == StringValue(value="2")
        assert values["GenesWithSignalPeptide"] == {
            "organism": MultiPickValue(values=[_PF])
        }
        assert clause == NumberRange.model_validate(
            {
                "field": "total_variants",
                "type": "number",
                "isRange": True,
                "includeUnknown": False,
                "value": {"min": 6},
            }
        )
