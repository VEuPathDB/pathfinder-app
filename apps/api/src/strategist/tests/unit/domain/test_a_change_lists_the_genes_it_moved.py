from __future__ import annotations

import pytest
from pydantic import ValidationError
from veupathdb.domain.parameters import InputDatasetValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.domain.root_genes import (
    NO_GENES,
    STEP_IDS_CAP,
    GeneMoves,
    RootGenes,
    gene_moves,
    listed_genes,
)
from strategist.domain.strategy_change import StrategyChange, strategy_change


def _genes(*ids: str) -> RootGenes:
    return listed_genes(len(ids), list(ids))


def test_added_and_dropped_are_the_ids_each_side_lacks() -> None:
    added, dropped = gene_moves(
        _genes("PF3D7_01", "PF3D7_02", "PF3D7_03"),
        _genes("PF3D7_02", "PF3D7_04", "PF3D7_03"),
    )

    assert added == GeneMoves(count=1, ids=("PF3D7_04",))
    assert dropped == GeneMoves(count=1, ids=("PF3D7_01",))


def test_a_first_build_adds_every_gene_it_lists() -> None:
    added, dropped = gene_moves(NO_GENES, _genes("PF3D7_01", "PF3D7_02"))

    assert added == GeneMoves(count=2, ids=("PF3D7_01", "PF3D7_02"))
    assert dropped == GeneMoves(count=0, ids=())


def test_a_result_at_the_cap_is_listed_whole() -> None:
    ids = [f"PF3D7_{n:05d}" for n in range(STEP_IDS_CAP)]

    at_the_cap = listed_genes(STEP_IDS_CAP, ids)
    added, dropped = gene_moves(at_the_cap, listed_genes(STEP_IDS_CAP - 1, ids[1:]))

    assert at_the_cap.ids is not None
    assert len(at_the_cap.ids) == STEP_IDS_CAP
    assert (added.count, dropped.ids) == (0, ("PF3D7_00000",))


def test_a_result_past_the_cap_lists_no_ids() -> None:
    ids = [f"PF3D7_{n:05d}" for n in range(STEP_IDS_CAP + 1)]

    past = listed_genes(STEP_IDS_CAP + 1, ids)
    added, dropped = gene_moves(_genes("PF3D7_00000"), past)

    assert past == RootGenes(total=STEP_IDS_CAP + 1)
    assert (added, dropped) == (GeneMoves(), GeneMoves())
    assert [m.model_dump(by_alias=True)["tooLarge"] for m in (added, dropped)] == [
        True,
        True,
    ]


def test_a_read_shorter_than_its_count_is_never_listed() -> None:
    partial = listed_genes(3, ["PF3D7_01", "PF3D7_02"])

    assert partial == RootGenes(total=3)
    assert gene_moves(partial, _genes("PF3D7_01")) == (GeneMoves(), GeneMoves())


def test_a_move_holds_as_many_ids_as_its_count() -> None:
    with pytest.raises(ValidationError):
        GeneMoves(count=2, ids=("PF3D7_01",))


def test_a_move_withheld_keeps_its_count_and_no_ids() -> None:
    withheld = GeneMoves(count=2, ids=("PF3D7_01", "PF3D7_02")).withheld()

    assert withheld.model_dump(by_alias=True) == {
        "count": 2,
        "ids": None,
        "tooLarge": False,
    }


def _search(step_id: str) -> StrategyAst:
    return StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id=step_id, search_name="GenesWithSignalPeptide", display_name="Signal"
        ),
        step_counts={step_id: 2},
    )


def _upload() -> StrategyAst:
    return StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="step_list",
            search_name="GeneByLocusTag",
            parameters={"ds_gene_ids": InputDatasetValue(dataset_id="1111")},
            display_name="My gene list",
        ),
        step_counts={"step_list": 2},
    )


def _change(before: StrategyAst | None, after: StrategyAst) -> StrategyChange:
    change = strategy_change(
        revision_id=7,
        before=before,
        after=after,
        sheets={},
        moved=gene_moves(_genes("PF3D7_01"), _genes("PF3D7_02")),
    )
    assert change is not None
    return change


def test_the_change_carries_the_genes_it_moved() -> None:
    change = _change(None, _search("step_sp"))

    dumped = change.model_dump(by_alias=True, mode="json")
    assert dumped["added"] == {"count": 1, "ids": ["PF3D7_02"], "tooLarge": False}
    assert dumped["dropped"] == {"count": 1, "ids": ["PF3D7_01"], "tooLarge": False}


def test_a_viewer_sees_the_counts_of_a_change_from_a_private_input() -> None:
    change = _change(_upload(), _search("step_sp"))

    shown = change.for_a_viewer()

    assert change.private_input
    assert (shown.added, shown.dropped) == (
        GeneMoves(count=1),
        GeneMoves(count=1),
    )


def test_a_viewer_sees_the_ids_of_a_change_from_public_searches() -> None:
    change = _change(_search("step_a"), _search("step_sp"))

    assert not change.private_input
    assert change.for_a_viewer() == change


def test_a_change_with_genes_unread_carries_no_moves() -> None:
    change = strategy_change(
        revision_id=7, before=None, after=_search("step_sp"), sheets={}, moved=None
    )

    assert change is not None
    assert (change.added, change.dropped) == (None, None)
