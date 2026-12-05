from __future__ import annotations

from uuid import UUID

from strategist.services.export.links import (
    FileAsk,
    ResultAsk,
    gene_set_link,
    result_link,
)

_THREAD = UUID("0f8fad5b-d9cb-469f-a165-70867728950e")


def test_a_result_link_names_the_step_the_format_and_the_columns() -> None:
    link = result_link(
        _THREAD,
        ResultAsk(format="tsv", step=100, columns=["gene_product", "organism"]),
    )

    assert link == (
        f"/strategist/api/v1/exports/conversations/{_THREAD}/result"
        "?format=tsv&step=100&columns=gene_product&columns=organism"
    )


def test_a_result_link_with_no_step_names_the_result_step() -> None:
    assert result_link(_THREAD, ResultAsk()) == (
        f"/strategist/api/v1/exports/conversations/{_THREAD}/result?format=csv"
    )


def test_a_gene_set_link_names_the_set() -> None:
    assert gene_set_link("gs1", FileAsk(columns=["gene_product"])) == (
        "/strategist/api/v1/gene-sets/gs1/file?format=csv&columns=gene_product"
    )
