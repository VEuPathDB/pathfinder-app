"""Unit tests for n-ary local combine funnel and anchor drop warnings."""

from __future__ import annotations

import asyncio

import pytest
from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp

from strategist.ai.lead.deps import LeadDeps
from strategist.ai.single.tools import build_single_toolset
from strategist.ai.tools.standalone import _draft_helpers, draft_tools
from strategist.ai.tools.standalone.draft_tools import (
    CombineDraftsResult,
    combine_drafts,
    probe_search,
)
from strategist.domain.strategy.draft import DraftSampleRecord, OrganismShare
from strategist.services.experiment.draft_probe import ProbedSearch
from strategist.services.experiment.variant_comparison import VariantInput, VariantSpec
from strategist.tests._support.run_context import lead_run_context
from strategist.tests._support.tool_returns import returned


def _probed(genes: list[str]) -> ProbedSearch:
    keys = frozenset((g, "PlasmoDB") for g in genes)
    return ProbedSearch(
        total_count=len(genes),
        genome_percent=0.5,
        read_to_cap=False,
        sample_genes=[
            DraftSampleRecord(
                gene_id=g,
                gene_name=f"NAME_{g}",
                product="kinase",
                organism="Plasmodium falciparum 3D7",
            )
            for g in genes[:1]
        ],
        organisms=[
            OrganismShare(organism="Plasmodium falciparum 3D7", count=len(genes))
        ],
        record_keys=keys,
        gene_ids=frozenset(genes),
        effective_params={"text_expression": "kinase"},
        flags=[],
    )


def _patch_probe(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, ProbedSearch],
) -> None:
    async def _build(
        ctx: RunContext[LeadDeps], search: VariantInput, *, record_type: str
    ) -> VariantSpec:
        del ctx
        return VariantSpec(
            label=search.label,
            search_name=search.search_name,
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
        return responses[spec.label]

    async def _details(
        site_id: str,
        record_type: str,
        gene_ids: list[str],
        *,
        extra_columns: tuple[str, ...] = (),
    ) -> list[DraftSampleRecord]:
        del site_id, record_type, extra_columns
        return [
            DraftSampleRecord(
                gene_id=gid,
                product=f"fetched {gid}",
                organism="Plasmodium falciparum 3D7",
            )
            for gid in gene_ids
        ]

    monkeypatch.setattr(draft_tools, "build_search", _build)
    monkeypatch.setattr(draft_tools, "run_probe_search", _probe)
    monkeypatch.setattr(_draft_helpers, "run_fetch_sample_details", _details)


def _search_input(label: str) -> VariantInput:
    return VariantInput(label=label, search_name="GenesByText", parameters={})


async def test_n_ary_combine_reports_funnel_and_draft_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "A": _probed(["G1", "G2", "G3", "G4"]),
            "B": _probed(["G1", "G2", "G3"]),
            "C": _probed(["G1", "G2"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(
        ctx,
        [_search_input("A"), _search_input("B"), _search_input("C")],
    )
    d1 = ctx.deps.drafts.get("d1")
    assert d1 is not None
    assert d1.summary.parameter_summary == "Text expression: A"

    out = await combine_drafts(
        ctx, ["d1", "d2", "d3"], CombineOp.INTERSECT, label="All three"
    )
    result = returned(out, CombineDraftsResult)

    assert result.combined_count == 2
    assert [(s.handle, s.input_count, s.cumulative_count) for s in result.funnel] == [
        ("d1", 4, 4),
        ("d2", 3, 3),
        ("d3", 2, 2),
    ]
    assert result.funnel[1].kept_percent == 75.0
    assert result.funnel[2].kept_percent == 66.67
    combined = ctx.deps.drafts.get(result.handle)
    assert combined is not None
    assert combined.summary.kept_percent == 50.0


async def test_combine_drafts_flags_warn_when_all_checked_anchors_drop_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "Left": _probed(["G1", "G2"]),
            "Right": _probed(["G2", "G3"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(ctx, [_search_input("Left"), _search_input("Right")])

    dropped_out = await combine_drafts(
        ctx,
        ["d1", "d2"],
        CombineOp.INTERSECT,
        check_gene_ids=["G1", "G3"],
    )
    dropped_res = returned(dropped_out, CombineDraftsResult)
    assert dropped_res.held_anchors == []
    assert dropped_res.not_held_anchors == ["G1", "G3"]
    assert [(f.kind, f.severity) for f in dropped_res.flags] == [
        ("no_anchors_held", "warn")
    ]
    assert dropped_res.flags[0].message == (
        "0 of 2 checked anchor genes survived this combine (G1, G3)."
    )

    kept_out = await combine_drafts(
        ctx,
        ["d1", "d2"],
        CombineOp.INTERSECT,
        check_gene_ids=["G2", "G3"],
    )
    kept_res = returned(kept_out, CombineDraftsResult)
    assert kept_res.held_anchors == ["G2"]
    assert kept_res.flags == []


def _scripted_agent(responses: list[ModelResponse]) -> Agent[LeadDeps, str]:
    idx = 0

    def _respond(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        nonlocal idx
        if idx < len(responses):
            reply = responses[idx]
            idx += 1
            return reply
        return ModelResponse(parts=[TextPart("done")])

    return Agent(
        FunctionModel(_respond),
        deps_type=LeadDeps,
        toolsets=[build_single_toolset()],
    )


async def test_combine_drafts_clears_prior_refusal_memory_when_handle_is_created(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "A": _probed(["G1", "G2"]),
            "B": _probed(["G2", "G3"]),
            "C": _probed(["G1", "G3"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(
        ctx, [_search_input("A"), _search_input("B"), _search_input("C")]
    )

    use_d4 = {
        "handles": ["d1", "d4"],
        "operator": "INTERSECT",
        "label": "Use d4",
    }
    make_d4 = {
        "handles": ["d2", "d3"],
        "operator": "UNION",
        "label": "Make d4",
    }
    agent = _scripted_agent(
        [
            ModelResponse(parts=[ToolCallPart("combine_drafts", use_d4)]),
            ModelResponse(parts=[ToolCallPart("combine_drafts", make_d4)]),
            ModelResponse(parts=[ToolCallPart("combine_drafts", use_d4)]),
        ]
    )
    result = await agent.run("combine", deps=ctx.deps)
    returns = [
        part
        for msg in result.all_messages()
        for part in msg.parts
        if isinstance(part, ToolReturnPart)
    ]

    assert [part.outcome for part in returns] == ["failed", "success", "success"]
    assert "Unknown draft handle 'd4'" in str(returns[0].content)
    assert ctx.deps.drafts.get("d5") is not None


async def test_same_step_combine_drafts_run_sequentially_without_racing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "A": _probed(["G1", "G2"]),
            "B": _probed(["G2", "G3"]),
            "C": _probed(["G1", "G3"]),
        },
    )
    active = 0
    max_active = 0

    async def _yielding_details(
        site_id: str,
        record_type: str,
        gene_ids: list[str],
        *,
        extra_columns: tuple[str, ...] = (),
    ) -> list[DraftSampleRecord]:
        nonlocal active, max_active
        del site_id, record_type, extra_columns
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return [
            DraftSampleRecord(
                gene_id=gid,
                product=f"fetched {gid}",
                organism="Plasmodium falciparum 3D7",
            )
            for gid in gene_ids
        ]

    monkeypatch.setattr(_draft_helpers, "run_fetch_sample_details", _yielding_details)

    ctx = lead_run_context()
    await probe_search(
        ctx, [_search_input("A"), _search_input("B"), _search_input("C")]
    )

    agent = _scripted_agent(
        [
            ModelResponse(
                parts=[
                    ToolCallPart(
                        "combine_drafts",
                        {
                            "handles": ["d2", "d3"],
                            "operator": "UNION",
                            "label": "Make d4",
                            "extra_columns": ["product"],
                        },
                    ),
                    ToolCallPart(
                        "combine_drafts",
                        {
                            "handles": ["d1", "d4"],
                            "operator": "INTERSECT",
                            "label": "Use d4",
                        },
                    ),
                ]
            )
        ]
    )
    result = await agent.run("combine", deps=ctx.deps)
    returns = [
        part
        for msg in result.all_messages()
        for part in msg.parts
        if isinstance(part, ToolReturnPart)
    ]

    assert [part.outcome for part in returns] == ["success", "success"]
    assert max_active == 1
    assert ctx.deps.drafts.get("d5") is not None


async def test_multi_input_union_preserves_zero_added_no_op_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "A": _probed(["G1", "G2"]),
            "B": _probed(["G1"]),
            "C": _probed(["G3"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(
        ctx, [_search_input("A"), _search_input("B"), _search_input("C")]
    )

    out = await combine_drafts(
        ctx, ["d1", "d2", "d3"], CombineOp.UNION, label="With subset middle"
    )
    res = returned(out, CombineDraftsResult)

    assert res.combined_count == 3
    assert any(flag.kind == "no_op_filter" for flag in res.flags)


async def test_nary_combine_names_intermediate_steps_plainly_without_part_numbers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_probe(
        monkeypatch,
        {
            "Signal peptide": _probed(["G1", "G2"]),
            "ExportPred": _probed(["G2", "G3"]),
            "Transmembrane": _probed(["G3", "G4"]),
            "RBC membrane": _probed(["G1", "G4"]),
        },
    )
    ctx = lead_run_context()
    await probe_search(
        ctx,
        [
            _search_input("Signal peptide"),
            _search_input("ExportPred"),
            _search_input("Transmembrane"),
            _search_input("RBC membrane"),
        ],
    )

    unioned = returned(
        await combine_drafts(
            ctx,
            ["d1", "d2", "d3", "d4"],
            CombineOp.UNION,
            label="Localization pool",
        ),
        CombineDraftsResult,
    )
    root = ctx.deps.drafts.get(unioned.handle)
    assert root is not None
    assert root.ast.display_name == "Localization pool"
    mid2 = root.ast.primary_input
    assert mid2 is not None
    assert mid2.display_name == "Signal peptide, ExportPred, or Transmembrane"
    mid1 = mid2.primary_input
    assert mid1 is not None
    assert mid1.display_name == "Signal peptide or ExportPred"

    custom = returned(
        await combine_drafts(
            ctx,
            ["d1", "d2", "d3", "d4"],
            CombineOp.INTERSECT,
            label="All localization",
            step_labels=["Secreted core", "Core plus TM"],
        ),
        CombineDraftsResult,
    )
    custom_root = ctx.deps.drafts.get(custom.handle)
    assert custom_root is not None
    assert custom_root.ast.primary_input is not None
    assert custom_root.ast.primary_input.display_name == "Core plus TM"
    assert custom_root.ast.primary_input.primary_input is not None
    assert custom_root.ast.primary_input.primary_input.display_name == "Secreted core"
