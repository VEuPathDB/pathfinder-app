from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.gene_preview import PREVIEW_ROWS, GenePreview, PreviewGene
from strategist.domain.unread import Unread

_URL = "https://qa.plasmodb.org/plasmo.qa/app/workspace/strategies/42/9001/summary:_default"


def _genes(count: int) -> tuple[PreviewGene, ...]:
    return tuple(
        PreviewGene(
            record_id=f"PF3D7_{index:07d}",
            product="erythrocyte membrane protein 1",
            organism="Plasmodium falciparum 3D7",
        )
        for index in range(count)
    )


def test_a_preview_holds_the_first_ten_genes_at_most() -> None:
    held = GenePreview(url=_URL, genes=_genes(PREVIEW_ROWS))

    with pytest.raises(ValidationError, match="at most 10"):
        GenePreview(url=_URL, genes=_genes(PREVIEW_ROWS + 1))
    assert [g.record_id for g in held.genes][-1] == "PF3D7_0000009"


def test_a_preview_the_site_did_not_answer_holds_no_genes() -> None:
    unread = Unread(reason="HTTP 503: down")

    with pytest.raises(ValidationError, match="holds no genes"):
        GenePreview(url=_URL, genes=_genes(1), not_read=unread)
    assert GenePreview(url=_URL, not_read=unread).genes == ()


def test_a_preview_links_to_a_page_on_the_site() -> None:
    with pytest.raises(ValidationError, match="pattern"):
        GenePreview(url="/strategies/42")
