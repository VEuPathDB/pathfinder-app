from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from strategist.services.gene_sets.types import GeneSet
from strategist.transport.http.routers.gene_sets._shared import to_response


def test_a_gene_set_response_carries_the_links_of_its_files() -> None:
    held = GeneSet(
        id="gs-kinases",
        user_id=uuid4(),
        site_id="plasmodb",
        name="kinases",
        gene_ids=["PF3D7_0100100"],
        source="strategy",
        created_at=datetime(2026, 9, 15, tzinfo=UTC),
    )

    assert to_response(held).model_dump(by_alias=True)["downloadUrls"] == {
        "csv": "/strategist/api/v1/gene-sets/gs-kinases/file?format=csv",
        "tsv": "/strategist/api/v1/gene-sets/gs-kinases/file?format=tsv",
    }
