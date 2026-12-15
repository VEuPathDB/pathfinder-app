"""Tests for round-tripping DraftWorkspace across parked turn checkpoints."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode

from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftSampleRecord,
    DraftStepSummary,
    DraftWorkspace,
)
from strategist.domain.strategy.draft_checkpoint import (
    SerializedDraftWorkspace,
    restore_draft_workspace,
    serialize_draft_workspace,
)


def _sample_workspace() -> DraftWorkspace:
    ws = DraftWorkspace()
    h1 = ws.next_handle()
    ast1 = StrategyStepNode(
        id=h1,
        search_name="GenesByText",
        display_name="Signal peptide candidates",
        parameters={"text_expression": StringValue(value="signal peptide")},
    )
    ws.add(
        DraftEntry(
            summary=DraftStepSummary(
                handle=h1,
                kind="leaf",
                label="Signal peptide candidates",
                search_name="GenesByText",
                total_count=2,
            ),
            ast=ast1,
            record_keys=frozenset({("PF3D7_0100100", "Plasmodium falciparum 3D7")}),
            gene_ids=frozenset({"PF3D7_0100100", "PF3D7_0200200"}),
            samples_by_id={
                "PF3D7_0100100": DraftSampleRecord(
                    gene_id="PF3D7_0100100",
                    product="CSP",
                    organism="Plasmodium falciparum 3D7",
                )
            },
        )
    )
    h2 = ws.next_handle()
    ast2 = StrategyStepNode(
        id=h2,
        search_name="GenesByText",
        display_name="Transmembrane candidates",
        parameters={"text_expression": StringValue(value="transmembrane")},
    )
    h3 = ws.next_handle()
    ast3 = StrategyStepNode(
        id=h3,
        search_name="__combine__",
        display_name="Combined",
        operator=CombineOp.INTERSECT,
        primary_input=ast1,
        secondary_input=ast2,
    )
    ws.add(
        DraftEntry(
            summary=DraftStepSummary(
                handle=h3,
                kind="combine",
                label="Combined",
                operator=CombineOp.INTERSECT,
                input_handles=[h1, h2],
                total_count=1,
            ),
            ast=ast3,
            record_keys=frozenset({("PF3D7_0100100",)}),
            gene_ids=frozenset({"PF3D7_0100100"}),
            samples_by_id={},
        )
    )
    return ws


def test_restore_none_returns_empty_workspace() -> None:
    restored = restore_draft_workspace(None)

    assert restored.order == []
    assert restored.entries == {}
    assert restored.committed is False
    assert restored.next_handle() == "d1"


def test_serialize_and_restore_round_trips_json_and_counter() -> None:
    original = _sample_workspace()
    dumped = serialize_draft_workspace(original).model_dump_json()
    validated = SerializedDraftWorkspace.model_validate_json(dumped)

    restored = restore_draft_workspace(validated)

    assert restored.order == ["d1", "d3"]
    assert restored.committed is False
    assert restored.next_handle() == "d4"
    assert restored.entries["d1"].gene_ids == frozenset(
        {"PF3D7_0100100", "PF3D7_0200200"}
    )
    assert restored.entries["d1"].record_keys == frozenset(
        {("PF3D7_0100100", "Plasmodium falciparum 3D7")}
    )
    assert restored.entries["d1"].samples_by_id["PF3D7_0100100"].product == "CSP"
    assert restored.entries["d3"].ast.operator == CombineOp.INTERSECT
