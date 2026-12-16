"""Tests for nested strategy labels across drafts and stated build trees."""

from __future__ import annotations

import pytest
from pydantic_ai import RunContext
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp
from veupathdb.wdk import WDKParameter
from veupathdb_mcp.catalog import BoundValues, read_under_parents

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.tools.standalone import draft_tools, stated_typing
from strategist.ai.tools.standalone.draft_tools import (
    CombineDraftsResult,
    combine_drafts,
    probe_search,
)
from strategist.ai.tools.standalone.stated_typing import StatedStepNode, typed_tree
from strategist.domain.strategy.expression_handles import StatedContext
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import (
    VariantInput,
    VariantSpec,
)
from strategist.tests._support.filter_reads import NoFilterReads
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


async def test_combine_drafts_sets_expanded_name_from_secondary_subdraft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counts = {
        "Main": ["G1", "G2", "G3"],
        "A": ["G1", "G2"],
        "B": ["G2", "G3"],
    }

    async def _build(
        ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
    ) -> VariantSpec:
        del ctx
        return VariantSpec(
            label=search.label,
            search_name="GenesByText",
            parameters={"text_expression": StringValue(value=search.label)},
            record_type=record_type,
        )

    async def _probe(
        site_id: str,
        spec: VariantSpec,
        *,
        sample_limit: int = 12,
        extra_columns: tuple[str, ...] = (),
    ) -> ProbedSearch:
        del site_id, sample_limit, extra_columns
        ids = frozenset(counts[spec.label])
        return ProbedSearch(
            total_count=len(ids),
            genome_percent=1.0,
            read_to_cap=False,
            effective_params={},
            sample_genes=[],
            record_keys=frozenset((gid, gid, "PlasmoDB") for gid in ids),
            gene_ids=ids,
            organisms=[],
            flags=[],
        )

    monkeypatch.setattr(draft_tools, "build_search", _build)
    monkeypatch.setattr(draft_tools, "run_probe_search", _probe)
    ctx = lead_run_context()
    await probe_search(
        ctx,
        [
            VariantInput(label="Main", search_name="GenesByText", parameters={}),
            VariantInput(label="A", search_name="GenesByText", parameters={}),
            VariantInput(label="B", search_name="GenesByText", parameters={}),
        ],
    )
    sub = returned(
        await combine_drafts(
            ctx,
            ["d2", "d3"],
            CombineOp.UNION,
            label="Export signals",
            sample_limit=0,
        ),
        CombineDraftsResult,
    )
    outer = returned(
        await combine_drafts(
            ctx,
            ["d1", sub.handle],
            CombineOp.INTERSECT,
            label="Main with signals",
            sample_limit=0,
        ),
        CombineDraftsResult,
    )
    entry = ctx.deps.drafts.get(outer.handle)
    assert entry is not None
    assert entry.ast.expanded_name == "Export signals"


async def test_typed_tree_preserves_expanded_name_on_combine_node(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _typed_values(
        about: StatedContext,
        search_name: str,
        stated: object,
        *,
        record_type: str | None = None,
        bound: object = None,
    ) -> BoundValues:
        del search_name, stated, record_type, bound

        async def _empty(context: dict[str, str]) -> list[WDKParameter]:
            del context
            return []

        return await read_under_parents(_empty, {}, NoFilterReads(), about=about)

    monkeypatch.setattr(stated_typing, "typed_values", _typed_values)
    stated = StatedStepNode.model_validate(
        {
            "operator": "INTERSECT",
            "expandedName": "Signal group",
            "primaryInput": {"searchName": "GenesByText", "parameters": {}},
            "secondaryInput": {
                "operator": "UNION",
                "primaryInput": {
                    "searchName": "GenesWithSignalPeptide",
                    "parameters": {},
                },
                "secondaryInput": {
                    "searchName": "GenesByTransmembraneDomains",
                    "parameters": {},
                },
            },
        }
    )

    node = await typed_tree(StatedContext(site_id="plasmodb"), stated)
    assert node.expanded_name == "Signal group"
