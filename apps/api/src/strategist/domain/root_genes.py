from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Self

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, computed_field, model_validator

STEP_IDS_CAP: Final = 5000


class RootGenes(CamelModel):
    model_config = ConfigDict(frozen=True)

    total: int
    ids: tuple[str, ...] | None = None

    @model_validator(mode="after")
    def _whole_or_none(self) -> Self:
        if self.ids is not None and len(self.ids) != self.total:
            msg = f"a listed result holds {self.total} ids, not {len(self.ids)}"
            raise ValueError(msg)
        return self


NO_GENES: Final = RootGenes(total=0, ids=())


def listed_genes(total: int, ids: Sequence[str]) -> RootGenes:
    unique = tuple(dict.fromkeys(ids))
    if total > STEP_IDS_CAP or len(unique) != total:
        return RootGenes(total=total)
    return RootGenes(total=total, ids=unique)


class GeneMoves(CamelModel):
    model_config = ConfigDict(frozen=True)

    count: int | None = None
    ids: tuple[str, ...] | None = None

    @computed_field
    def too_large(self) -> bool:
        return self.count is None

    @model_validator(mode="after")
    def _as_many_ids_as_the_count(self) -> Self:
        if self.ids is not None and len(self.ids) != self.count:
            msg = f"a move of {self.count} genes lists {len(self.ids)} ids"
            raise ValueError(msg)
        return self

    def withheld(self) -> GeneMoves:
        return self.model_copy(update={"ids": None})


def _moved(ids: tuple[str, ...]) -> GeneMoves:
    return GeneMoves(count=len(ids), ids=ids)


def gene_moves(before: RootGenes, after: RootGenes) -> tuple[GeneMoves, GeneMoves]:
    if before.ids is None or after.ids is None:
        return GeneMoves(), GeneMoves()
    held, now = set(before.ids), set(after.ids)
    return (
        _moved(tuple(gene for gene in after.ids if gene not in held)),
        _moved(tuple(gene for gene in before.ids if gene not in now)),
    )


__all__ = [
    "NO_GENES",
    "STEP_IDS_CAP",
    "GeneMoves",
    "RootGenes",
    "gene_moves",
    "listed_genes",
]
