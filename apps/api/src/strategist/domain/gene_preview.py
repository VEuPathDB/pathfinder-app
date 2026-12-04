from __future__ import annotations

from typing import Final, Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, model_validator

from strategist.domain.unread import Unread

GENE_PREVIEW_PART: Final = "data-gene-preview"
PREVIEW_ROWS: Final = 10


class PreviewGene(CamelModel):
    model_config = ConfigDict(frozen=True)

    record_id: str = Field(min_length=1)
    product: str = ""
    organism: str = ""


class GenePreview(CamelModel):
    model_config = ConfigDict(frozen=True)

    url: str = Field(pattern=r"^https?://")
    genes: tuple[PreviewGene, ...] = Field(default=(), max_length=PREVIEW_ROWS)
    not_read: Unread | None = None

    @model_validator(mode="after")
    def _an_unread_preview_holds_no_genes(self) -> Self:
        if self.not_read is not None and self.genes:
            msg = "a preview the site did not answer holds no genes"
            raise ValueError(msg)
        return self
