from __future__ import annotations

import pytest
from pydantic_ai.exceptions import ModelRetry
from veupathdb.domain.parameters import PhyleticTree
from veupathdb.testing.wdk_fixtures import load_recorded
from veupathdb.wdk import WDKAnswer, ortho_taxonomy_of
from veupathdb_mcp.catalog import PhyleticExpressionResult, PhyleticPattern

from strategist.ai.single import tools
from strategist.ai.tools.standalone import orthomcl_expressions
from strategist.tests._support.synthetic_taxonomy import pattern
from strategist.tests.unit.ai._single_turns import empty_strategy, single_context


async def _recorded_taxonomy(site_id: str) -> PhyleticTree | None:
    del site_id
    return ortho_taxonomy_of(
        WDKAnswer.model_validate(load_recorded("orthomcl_taxonomy").body)
    )


async def test_a_name_the_taxonomy_lacks_is_sent_back_before_the_site_is_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[PhyleticPattern] = []

    async def _write(
        site_id: str, written: PhyleticPattern
    ) -> PhyleticExpressionResult:
        asked.append(written)
        raise AssertionError(site_id)

    monkeypatch.setattr(orthomcl_expressions, "ortho_taxonomy", _recorded_taxonomy)
    monkeypatch.setattr(orthomcl_expressions, "answer_phyletic_pattern", _write)
    unnamed = pattern(
        {
            "kind": "count",
            "of": {"kind": "each_species_of", "codes": ["Plasmodium imaginarium"]},
            "measure": "genomes",
            "condition": "at_least",
            "value": 2,
        }
    )

    with pytest.raises(ModelRetry, match="Plasmodium imaginarium"):
        await tools.write_phyletic_expression(single_context(empty_strategy()), unnamed)

    assert asked == []
