"""Behavioral invariants for the pure draft domain models, flag calculators,
and in-memory turn workspace."""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import CombineOp, StrategyStepNode, flatten_tree

from strategist.domain.strategy.draft import (
    DraftEntry,
    DraftSampleRecord,
    DraftSnapshot,
    DraftStepSummary,
    DraftWorkspace,
    OrganismShare,
    combine_sanity_flags,
    leaf_sanity_flags,
    reconciliation_flags,
)


def _leaf_node(step_id: str, text: str = "kinase") -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="GenesByText",
        display_name=f"Search {text}",
        parameters={"text_expression": StringValue(value=text)},
    )


def _combine_node(
    step_id: str,
    left: StrategyStepNode,
    right: StrategyStepNode,
    operator: CombineOp = CombineOp.INTERSECT,
) -> StrategyStepNode:
    return StrategyStepNode(
        id=step_id,
        search_name="__combine__",
        display_name=f"Combine {left.id} {operator.value} {right.id}",
        operator=operator,
        primary_input=left,
        secondary_input=right,
    )


class TestLeafSanityFlags:
    def test_empty_result_produces_error(self) -> None:
        flags = leaf_sanity_flags(
            total_count=0,
            genome_percent=0.0,
            organisms=[],
            read_to_cap=False,
            expected_single_organism=True,
        )
        assert [(f.kind, f.severity) for f in flags] == [("empty_result", "error")]

    def test_near_whole_genome_threshold_at_85_percent(self) -> None:
        below = leaf_sanity_flags(
            total_count=4500,
            genome_percent=84.99,
            organisms=[OrganismShare(organism="Plasmodium falciparum 3D7", count=4500)],
            read_to_cap=False,
            expected_single_organism=True,
        )
        at_threshold = leaf_sanity_flags(
            total_count=4600,
            genome_percent=85.0,
            organisms=[OrganismShare(organism="Plasmodium falciparum 3D7", count=4600)],
            read_to_cap=False,
            expected_single_organism=True,
        )
        assert below == []
        assert [(f.kind, f.severity) for f in at_threshold] == [
            ("near_whole_genome", "warn")
        ]

    def test_multi_organism_spread_for_single_organism_expectation(self) -> None:
        organisms = [
            OrganismShare(organism="Plasmodium falciparum 3D7", count=40),
            OrganismShare(organism="Plasmodium vivax P01", count=12),
        ]
        single_expected = leaf_sanity_flags(
            total_count=52,
            genome_percent=None,
            organisms=organisms,
            read_to_cap=False,
            expected_single_organism=True,
        )
        multi_allowed = leaf_sanity_flags(
            total_count=52,
            genome_percent=None,
            organisms=organisms,
            read_to_cap=False,
            expected_single_organism=False,
        )
        assert [(f.kind, f.severity) for f in single_expected] == [
            ("multi_organism_spread", "warn")
        ]
        assert multi_allowed == []

    def test_multi_organism_spread_above_three_even_when_unconstrained(self) -> None:
        three = [OrganismShare(organism=f"Org {i}", count=10) for i in range(3)]
        four = [OrganismShare(organism=f"Org {i}", count=10) for i in range(4)]
        assert (
            leaf_sanity_flags(
                total_count=30,
                genome_percent=None,
                organisms=three,
                read_to_cap=False,
                expected_single_organism=False,
            )
            == []
        )
        flags = leaf_sanity_flags(
            total_count=40,
            genome_percent=None,
            organisms=four,
            read_to_cap=False,
            expected_single_organism=False,
        )
        assert [(f.kind, f.severity) for f in flags] == [
            ("multi_organism_spread", "warn")
        ]

    def test_read_cap_exceeded_produces_warn(self) -> None:
        flags = leaf_sanity_flags(
            total_count=60_000,
            genome_percent=None,
            organisms=[OrganismShare(organism="Toxoplasma gondii ME49", count=60_000)],
            read_to_cap=True,
            expected_single_organism=True,
        )
        assert [(f.kind, f.severity) for f in flags] == [("read_cap_exceeded", "warn")]


class TestCombineSanityFlags:
    def test_intersect_with_disjoint_organisms_flags_disjoint_error(self) -> None:
        flags = combine_sanity_flags(
            operator=CombineOp.INTERSECT,
            left_count=100,
            right_count=50,
            combined_count=0,
            left_organisms=["Plasmodium falciparum 3D7"],
            right_organisms=["Plasmodium vivax P01"],
        )
        assert [(f.kind, f.severity) for f in flags] == [
            ("disjoint_organisms", "error")
        ]

    def test_intersect_empty_with_overlapping_or_unknown_organisms_flags_empty_result(
        self,
    ) -> None:
        overlapping = combine_sanity_flags(
            operator=CombineOp.INTERSECT,
            left_count=100,
            right_count=50,
            combined_count=0,
            left_organisms=["Plasmodium falciparum 3D7"],
            right_organisms=["Plasmodium falciparum 3D7"],
        )
        unknown_right = combine_sanity_flags(
            operator=CombineOp.INTERSECT,
            left_count=100,
            right_count=50,
            combined_count=0,
            left_organisms=["Plasmodium falciparum 3D7"],
            right_organisms=[],
        )
        assert [(f.kind, f.severity) for f in overlapping] == [
            ("empty_result", "error")
        ]
        assert [(f.kind, f.severity) for f in unknown_right] == [
            ("empty_result", "error")
        ]

    def test_intersect_no_op_filter_at_98_percent_retention(self) -> None:
        at_98 = combine_sanity_flags(
            operator=CombineOp.INTERSECT,
            left_count=100,
            right_count=500,
            combined_count=98,
            left_organisms=["Pf3D7"],
            right_organisms=["Pf3D7"],
        )
        at_97 = combine_sanity_flags(
            operator=CombineOp.INTERSECT,
            left_count=100,
            right_count=500,
            combined_count=97,
            left_organisms=["Pf3D7"],
            right_organisms=["Pf3D7"],
        )
        assert [(f.kind, f.severity) for f in at_98] == [("no_op_filter", "warn")]
        assert at_97 == []

    def test_minus_no_op_filter_when_nothing_removed(self) -> None:
        unchanged = combine_sanity_flags(
            operator=CombineOp.MINUS,
            left_count=120,
            right_count=40,
            combined_count=120,
            left_organisms=["Pf3D7"],
            right_organisms=["Pf3D7"],
        )
        removed_one = combine_sanity_flags(
            operator=CombineOp.MINUS,
            left_count=120,
            right_count=40,
            combined_count=119,
            left_organisms=["Pf3D7"],
            right_organisms=["Pf3D7"],
        )
        assert [(f.kind, f.severity) for f in unchanged] == [("no_op_filter", "warn")]
        assert removed_one == []

    def test_union_no_op_filter_when_zero_records_added(self) -> None:
        subset_union = combine_sanity_flags(
            operator=CombineOp.UNION,
            left_count=294,
            right_count=124,
            combined_count=294,
            left_organisms=["Pf3D7"],
            right_organisms=["Pf3D7"],
        )
        added_union = combine_sanity_flags(
            operator=CombineOp.UNION,
            left_count=294,
            right_count=124,
            combined_count=310,
            left_organisms=["Pf3D7"],
            right_organisms=["Pf3D7"],
        )
        assert [(f.kind, f.severity) for f in subset_union] == [
            ("no_op_filter", "warn")
        ]
        assert "0 new records" in subset_union[0].message
        assert added_union == []


class TestReconciliationFlags:
    def test_flags_missing_and_mismatched_counts(self) -> None:
        flags = reconciliation_flags(
            draft_counts={"d1": 100, "d2": 50, "d3": 25},
            wdk_counts={"d1": 100, "d2": 48, "d3": None},
        )
        assert len(flags) == 2
        assert all(f.kind == "count_drift" and f.severity == "warn" for f in flags)
        assert "d2" in flags[0].message
        assert "d3" in flags[1].message


class TestDraftWorkspaceAndSerialization:
    def test_handles_anchors_commit_and_expected_step_counts(self) -> None:
        ws = DraftWorkspace()
        h1 = ws.next_handle()
        h2 = ws.next_handle()
        h3 = ws.next_handle()
        assert (h1, h2, h3) == ("d1", "d2", "d3")

        ast1 = _leaf_node("step_1", "kinase")
        ast2 = _leaf_node("step_2", "rhoptry")
        ast3 = _combine_node("step_3", ast1, ast2)

        sample1 = DraftSampleRecord(
            gene_id="PF3D7_0100100",
            gene_name="KIN1",
            product="protein kinase",
            organism="Plasmodium falciparum 3D7",
        )
        ws.add(
            DraftEntry(
                summary=DraftStepSummary(
                    handle=h1,
                    kind="leaf",
                    label="Kinase genes",
                    search_name="GenesByText",
                    total_count=42,
                    sample_genes=[sample1],
                ),
                ast=ast1,
                record_keys=frozenset({("PF3D7_0100100", "PlasmoDB")}),
                gene_ids=frozenset({"PF3D7_0100100"}),
                samples_by_id={"PF3D7_0100100": sample1},
            )
        )
        ws.add(
            DraftEntry(
                summary=DraftStepSummary(
                    handle=h2,
                    kind="leaf",
                    label="Rhoptry genes",
                    search_name="GenesByText",
                    total_count=18,
                ),
                ast=ast2,
                record_keys=frozenset(),
                gene_ids=frozenset(),
                samples_by_id={},
            )
        )
        ws.add(
            DraftEntry(
                summary=DraftStepSummary(
                    handle=h3,
                    kind="combine",
                    label="Kinase INTERSECT Rhoptry",
                    operator=CombineOp.INTERSECT,
                    left_handle=h1,
                    right_handle=h2,
                    total_count=5,
                ),
                ast=ast3,
                record_keys=frozenset(),
                gene_ids=frozenset(),
                samples_by_id={},
            )
        )

        updated = ws.update_anchors(h1, {"PF3D7_0100100": True, "PF3D7_0200100": False})
        assert updated.summary.checked_anchors == {
            "PF3D7_0100100": True,
            "PF3D7_0200100": False,
        }
        assert ws.get(h1) == updated
        assert ws.get("missing") is None

        tree, expected = ws.materialize_for_commit(h3)
        assert tree == ast3
        assert expected == {"step_1": 42, "step_2": 18, "step_3": 5}

        with pytest.raises(KeyError):
            ws.materialize_for_commit("missing")

        with pytest.raises(KeyError):
            ws.update_anchors("missing", {"PF3D7_0100100": True})

        ws.mark_committed()
        snap = ws.snapshot(active_handle=h3)
        assert isinstance(snap, DraftSnapshot)
        assert snap.committed is True
        assert snap.active_handle == h3
        assert [s.handle for s in snap.steps] == ["d1", "d2", "d3"]

        dumped = snap.model_dump(by_alias=True, mode="json")
        assert dumped["activeHandle"] == "d3"
        assert dumped["steps"][0]["totalCount"] == 42
        assert dumped["steps"][0]["checkedAnchors"] == {
            "PF3D7_0100100": True,
            "PF3D7_0200100": False,
        }

    def test_materialize_for_commit_clones_reused_leaf_and_combine_subtrees(
        self,
    ) -> None:
        ws = DraftWorkspace()
        ast_shared_leaf = _leaf_node("d1", "signal peptide")
        ast_left_only = _leaf_node("d2", "asexual")
        ast_right_only = _leaf_node("d3", "gametocyte")
        ast_shared_combine = _combine_node(
            "d4", ast_shared_leaf, ast_left_only, CombineOp.INTERSECT
        )
        ast_branch_left = _combine_node(
            "d5", ast_shared_combine, ast_left_only, CombineOp.UNION
        )
        ast_branch_right = _combine_node(
            "d6", ast_shared_combine, ast_right_only, CombineOp.INTERSECT
        )
        ast_root = _combine_node(
            "d7", ast_branch_left, ast_branch_right, CombineOp.UNION
        )

        for handle, ast, count in (
            ("d1", ast_shared_leaf, 479),
            ("d2", ast_left_only, 1653),
            ("d3", ast_right_only, 2421),
            ("d4", ast_shared_combine, 100),
            ("d5", ast_branch_left, 1653),
            ("d6", ast_branch_right, 52),
            ("d7", ast_root, 1660),
        ):
            kind = "leaf" if ast.operator is None else "combine"
            ws.add(
                DraftEntry(
                    summary=DraftStepSummary(
                        handle=handle,
                        kind=kind,
                        label=handle,
                        total_count=count,
                    ),
                    ast=ast,
                    record_keys=frozenset(),
                    gene_ids=frozenset(),
                    samples_by_id={},
                )
            )

        tree, expected = ws.materialize_for_commit("d7")
        flat = flatten_tree(tree)

        assert len(flat) == 11
        assert len(set(flat)) == 11
        assert "d1_copy_2" in flat
        assert "d2_copy_2" in flat
        assert "d2_copy_3" in flat
        assert "d4_copy_2" in flat

        # Cloned nodes keep original parameters without sharing mutable dicts.
        assert flat["d1_copy_2"].parameters == flat["d1"].parameters
        assert flat["d1_copy_2"].parameters is not flat["d1"].parameters
        assert expected["d1"] == 479
        assert expected["d1_copy_2"] == 479
        assert expected["d2_copy_3"] == 1653
        assert expected["d4"] == 100
        assert expected["d4_copy_2"] == 100
        assert expected["d7"] == 1660
