"""Which of the genes a turn asked about one catalog search holds."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

from strategist.domain.record_page import ListedRecord


class JudgedGenes(CamelModel):
    model_config = ConfigDict(frozen=True)

    held: list[str] = Field(default_factory=list)
    not_held: list[str] = Field(default_factory=list)
    unread: list[str] = Field(default_factory=list)


def judged_genes(
    asked: Sequence[str], found: Collection[str], total: int
) -> JudgedGenes:
    """Which asked ids the found ids hold. An id the found ids lack is not held
    only when they are the whole result of ``total`` genes."""
    found_ids = set(found)
    complete = len(found_ids) >= total
    ordered = list(dict.fromkeys(asked))
    missing = [gene for gene in ordered if gene not in found_ids]
    return JudgedGenes(
        held=[gene for gene in ordered if gene in found_ids],
        not_held=missing if complete else [],
        unread=[] if complete else missing,
    )


class MembershipFact(CamelModel):
    """The asked genes in the order they were asked, each with its page, and
    which of them the search holds. An unread id lies past the capped read of
    the search, so the search may hold it."""

    model_config = ConfigDict(frozen=True)

    search_label: str
    records: list[ListedRecord] = Field(default_factory=list)
    held: list[str] = Field(default_factory=list)
    unread: list[str] = Field(default_factory=list)

    def not_held(self) -> list[str]:
        """The asked ids that the whole read of the search does not hold."""
        judged = {*self.held, *self.unread}
        return [r.record_id for r in self.records if r.record_id not in judged]

    def lines(self) -> list[str]:
        label = self.search_label
        rows = (
            (f"Held by {label}", self.held),
            (f"Not held by {label}", self.not_held()),
            (f"Past the read of {label}", self.unread),
        )
        return [f"{title}: {', '.join(ids)}" for title, ids in rows if ids]

    def redacted(self, redact: Callable[[str], str]) -> MembershipFact:
        return self.model_copy(update={"search_label": redact(self.search_label)})


__all__ = ["JudgedGenes", "MembershipFact", "judged_genes"]
