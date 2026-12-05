from __future__ import annotations

from typing import Any

from veupathdb.domain.parameters import InputDatasetValue, StringValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode

from strategist.domain.owner_reads import without_owner_reads
from strategist.domain.root_genes import gene_moves, listed_genes
from strategist.domain.strategy_change import STRATEGY_CHANGE_PART, strategy_change


def _list_step(value: InputDatasetValue | StringValue) -> StrategyAst:
    return StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(
            id="step_list",
            search_name="GeneByLocusTag",
            parameters={"ds_gene_ids": value},
            display_name="Genes by locus tag",
        ),
        step_counts={"step_list": 2},
    )


def _chunk(before: StrategyAst, after: StrategyAst) -> dict[str, Any]:
    change = strategy_change(
        revision_id=3,
        before=before,
        after=after,
        sheets={},
        moved=gene_moves(
            listed_genes(2, ["PF3D7_0100100", "PF3D7_0100200"]),
            listed_genes(2, ["PF3D7_0100200", "PF3D7_0100300"]),
        ),
    )
    assert change is not None
    return {
        "type": STRATEGY_CHANGE_PART,
        "data": change.model_dump(by_alias=True, mode="json"),
    }


def test_a_viewer_of_a_change_from_an_upload_sees_counts_and_no_ids() -> None:
    chunk = _chunk(
        _list_step(InputDatasetValue(dataset_id="1111")),
        _list_step(InputDatasetValue(dataset_id="2222")),
    )

    [shown] = without_owner_reads([chunk])

    assert (shown["data"]["added"], shown["data"]["dropped"]) == (
        {"count": 1, "ids": None, "tooLarge": False},
        {"count": 1, "ids": None, "tooLarge": False},
    )
    assert "PF3D7_0100" not in str(shown)


def test_a_viewer_of_a_change_from_public_searches_sees_its_ids() -> None:
    chunk = _chunk(
        _list_step(StringValue(value="PF3D7_0100100")),
        _list_step(StringValue(value="PF3D7_0100300")),
    )

    [shown] = without_owner_reads([chunk])

    assert shown["data"]["added"]["ids"] == ["PF3D7_0100300"]
    assert shown["data"]["dropped"]["ids"] == ["PF3D7_0100100"]
