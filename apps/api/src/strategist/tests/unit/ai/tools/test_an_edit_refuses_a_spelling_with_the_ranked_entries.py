from __future__ import annotations

import pytest
from pydantic_ai import ModelRetry
from veupathdb.domain.strategy import StrategyStepNode

from strategist.ai.tools.standalone.strategy_edits import update_leaf_params
from strategist.tests._support.recorded_searches import (
    serve_stated_reads,
    suite_search,
)
from strategist.tests.unit.ai.tools._apply_operations_stubs import (
    context_and_commit,
    graph_with,
)

_TAXON = suite_search("search_genes_by_taxon")
_PF = "Plasmodium falciparum 3D7"


async def _edited(monkeypatch: pytest.MonkeyPatch, organism: str) -> str:
    serve_stated_reads(monkeypatch, [_TAXON])
    ctx, _ = context_and_commit(
        graph_with(StrategyStepNode(id="step_t", search_name="GenesByTaxon")), []
    )
    with pytest.raises(ModelRetry) as refused:
        await update_leaf_params(ctx, "step_t", {"organism": [organism]})
    return refused.value.message


def _candidates(refusal: str) -> str:
    return refusal.split("Candidates: ", 1)[1].rsplit(". Nothing was", 1)[0]


async def test_an_edit_refuses_a_spelling_with_the_entry_it_names_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refusal = await _edited(monkeypatch, "P. falciparum 3D7")

    assert refusal.startswith("GenesByTaxon: organism has no entry 'P. falciparum")
    assert _candidates(refusal).startswith(_PF)
