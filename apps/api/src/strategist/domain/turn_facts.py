"""The facts a turn shows beside the reply: the strategy's steps and counts,
what the turn read and measured, and what it saved or was refused."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field

from strategist.domain.caveats import Caveat
from strategist.domain.comparison_facts import ComparisonFact
from strategist.domain.control_result_facts import ControlResultFact
from strategist.domain.count_words import counted
from strategist.domain.last_change import LastChange
from strategist.domain.membership_facts import MembershipFact
from strategist.domain.read_facts import ReadFact
from strategist.domain.record_facts import ListedFact, SourceFact
from strategist.domain.removal_facts import RemovalFact
from strategist.domain.statistic_facts import StatisticFact
from strategist.domain.tally_facts import TallyFact

type SavedKind = Literal["gene_set", "control_set"]


def _counted(count: int | None, noun: str) -> str:
    return "count not available" if count is None else counted(count, noun)


def _with_before(count: int | None, before: int | None, noun: str) -> str:
    if before is None:
        return _counted(count, noun)
    return f"{_counted(count, noun)}, {_counted(before, noun)} before this turn's edit"


class StepFact(CamelModel):
    """One step of the strategy. ``step_id`` names the step; the facts part
    does not show it."""

    model_config = ConfigDict(frozen=True)

    step_id: str
    display_name: str
    count: int | None = None
    # What the site answered when it refused the step, whole.
    error: str = ""
    # The count the step held before this turn's first edit of it.
    count_before: int | None = None
    removals: list[RemovalFact] = Field(default_factory=list)
    record_noun: str = "gene"

    @computed
    def count_text(self) -> str:
        return _with_before(self.count, self.count_before, self.record_noun)

    @computed
    def removal_lines(self) -> list[str]:
        return [removal.line(self.record_noun) for removal in self.removals]

    def lines(self) -> list[str]:
        return [
            f"{self.display_name}: {self.count_text}",
            *self.removal_lines,
            *([self.error] if self.error else []),
        ]

    def redacted(self, redact: Callable[[str], str]) -> StepFact:
        return self.model_copy(
            update={
                "display_name": redact(self.display_name),
                "error": redact(self.error),
                "removals": [
                    r.model_copy(update={"input_name": redact(r.input_name)})
                    for r in self.removals
                ],
            }
        )


class SavedSetFact(CamelModel):
    """A gene set or a control set this conversation saved on this turn."""

    model_config = ConfigDict(frozen=True)

    kind: SavedKind
    name: str
    count: int | None = None
    record_noun: str = "gene"

    @computed
    def text(self) -> str:
        what = "gene set" if self.kind == "gene_set" else "control set"
        held = (
            "" if self.count is None else f", {_counted(self.count, self.record_noun)}"
        )
        return f"Saved {what} {self.name}{held}"

    def redacted(self, redact: Callable[[str], str]) -> SavedSetFact:
        return self.model_copy(update={"name": redact(self.name)})


class UnsavedSetFact(CamelModel):
    model_config = ConfigDict(frozen=True)

    count: int
    cap: int
    record_noun: str = "gene"

    @computed
    def sentence(self) -> str:
        return (
            f"The result was not saved as a gene set: it holds "
            f"{counted(self.count, self.record_noun)}, "
            f"more than the {self.cap:,} a gene set holds"
        )


class StrategyLinkFact(CamelModel):
    model_config = ConfigDict(frozen=True)

    site_id: str = Field(min_length=1)
    url: str = Field(pattern=r"^https?://")

    def redacted(self, redact: Callable[[str], str]) -> StrategyLinkFact:
        return self.model_copy(update={"url": redact(self.url)})


UNCHECKED_PROSE = "Some statements in this reply were not checked against the result."


class TurnFacts(CamelModel):
    """Everything a turn shows beside its reply. A comparison on its card,
    ``statistics`` and ``tallies`` alone make no facts part: their cards show
    them."""

    model_config = ConfigDict(frozen=True)

    record_noun: str = "gene"
    steps: list[StepFact] = Field(default_factory=list)
    root_count: int | None = None
    # The root's count before this turn's first edit.
    root_count_before: int | None = None
    # The strategy's most recent change, made by this turn or an earlier one.
    last_change: LastChange | None = None
    strategy_link: StrategyLinkFact | None = None
    shows_strategy: bool = False
    caveats: list[Caveat] = Field(default_factory=list)
    saved: list[SavedSetFact] = Field(default_factory=list)
    unsaved: UnsavedSetFact | None = None
    control_results: list[ControlResultFact] = Field(default_factory=list)
    # What the turn's reads returned, each under the step it was read from.
    sources: list[SourceFact] = Field(default_factory=list)
    # The ids each listing of this turn returned, under the step it listed.
    listed: list[ListedFact] = Field(default_factory=list)
    # The records the conversation showed last, before this turn. A record
    # reference of the note links them; the facts part draws no row for them.
    shown_before: list[SourceFact] = Field(default_factory=list, exclude=True)
    comparisons: list[ComparisonFact] = Field(default_factory=list)
    memberships: list[MembershipFact] = Field(default_factory=list)
    # The statistics the EDA service computed on the thread. Their card shows them.
    statistics: list[StatisticFact] = Field(default_factory=list)
    reads: list[ReadFact] = Field(default_factory=list)
    # The column tallies this turn ran. Their card shows them.
    tallies: list[TallyFact] = Field(default_factory=list)
    result_step_id: int | None = None
    refusal: str = ""
    unchecked: str = ""

    def empty(self) -> bool:
        return not any(
            (
                self.steps,
                self.strategy_link,
                self.caveats,
                self.saved,
                self.unsaved,
                self.control_results,
                self.sources,
                self.listed,
                self.memberships,
                self.reads,
                [c for c in self.comparisons if not c.on_its_card],
                self.refusal,
                self.unchecked,
            )
        )

    @computed
    def size_text(self) -> str | None:
        return (
            None
            if self.root_count is None
            else counted(self.root_count, self.record_noun)
        )

    @computed
    def caveats_text(self) -> str | None:
        return counted(len(self.caveats), "caveat") if self.caveats else None

    @computed
    def result_text(self) -> str | None:
        if self.root_count is None:
            return None
        counts = _with_before(self.root_count, self.root_count_before, self.record_noun)
        return f"Result: {counts}"

    @computed
    def count_rows(self) -> list[str]:
        return [
            variant.row(self.record_noun)
            for comparison in self.comparisons
            if not comparison.on_its_card
            for variant in comparison.variants
        ]

    def strategy_url(self) -> str | None:
        return None if self.strategy_link is None else self.strategy_link.url

    def step(self, step_id: str) -> StepFact | None:
        """The step or criterion of that id, or None."""
        return next((s for s in self.steps if s.step_id == step_id), None)

    def _listed_records(self) -> list[SourceFact]:
        """The ids this turn's listings returned, then those its membership
        checks asked about, then the records its table reads named, each with its page."""
        records = [
            *(r for fact in self.listed for r in fact.records),
            *(r for m in self.memberships for r in m.records),
            *(read.record for read in self.reads if read.record is not None),
        ]
        return [SourceFact(url=r.url, record_id=r.record_id) for r in records]

    def listed_record_ids(self) -> list[str]:
        """The ids this turn's listings returned and its checks asked about, once."""
        return list(dict.fromkeys(s.record_id for s in self._listed_records()))

    def shown_records(self) -> list[SourceFact]:
        """The records this turn's listings returned and its checks asked about,
        then those its reads returned, each once and as its read shows it."""
        listed = {s.record_id: s for s in self._listed_records()}
        read = {s.record_id: s for s in self.sources if s.record_id}
        return list({**listed, **read}.values())

    def record_ids(self) -> list[str]:
        """The ids of the records this turn shows, in the order it shows them."""
        return [s.record_id for s in self.shown_records()]

    def citable_records(self) -> list[SourceFact]:
        """Every record a record reference renders: this turn's reads and the
        this turn's listings, then the records shown before. The first record of
        an id renders."""
        read = [s for s in self.sources if s.record_id]
        return [*read, *self._listed_records(), *self.shown_before]

    def lines(self) -> list[str]:
        """Every line the facts part shows, in the order it shows them, a row
        for each compared variant and each statistic, which their cards draw."""
        noun = self.record_noun
        return [
            *(line for step in self.steps for line in self._step_rows(step)),
            *([] if self.result_text is None else [self.result_text]),
            *([] if self.last_change is None else [self.last_change.line(noun)]),
            *([] if (url := self.strategy_url()) is None else [url]),
            *(caveat.sentence for caveat in self.caveats),
            *(saved.text for saved in self.saved),
            *([] if self.unsaved is None else [self.unsaved.sentence]),
            *(result.sentence for result in self.control_results),
            *(v.row(noun) for c in self.comparisons for v in c.variants),
            *(line for m in self.memberships for line in m.lines()),
            *(line for s in self.statistics for line in s.lines()),
            *(line for a in self.reads for line in a.lines()),
            *(line for t in self.tallies for line in t.lines(self.result_step_id)),
            *(s.line() for s in self.sources if not s.step_id),
            *([self.refusal] if self.refusal else []),
        ]

    def _step_rows(self, step: StepFact) -> list[str]:
        return [
            *step.lines(),
            *(s.line() for s in self.sources if s.step_id == step.step_id),
            *(
                listed.line()
                for listed in self.listed
                if listed.step_id == step.step_id
            ),
        ]

    def text(self) -> str:
        return "\n".join(self.lines())

    def redacted(self, redact: Callable[[str], str]) -> TurnFacts:
        return self.model_copy(
            update={
                "steps": [step.redacted(redact) for step in self.steps],
                "last_change": self.last_change and self.last_change.redacted(redact),
                "strategy_link": self.strategy_link
                and self.strategy_link.redacted(redact),
                "caveats": [caveat.redacted(redact) for caveat in self.caveats],
                "saved": [saved.redacted(redact) for saved in self.saved],
                "control_results": [
                    result.redacted(redact) for result in self.control_results
                ],
                "sources": [source.redacted(redact) for source in self.sources],
                "listed": [listed.redacted(redact) for listed in self.listed],
                "shown_before": [s.redacted(redact) for s in self.shown_before],
                "comparisons": [c.redacted(redact) for c in self.comparisons],
                "memberships": [m.redacted(redact) for m in self.memberships],
                "statistics": [s.redacted(redact) for s in self.statistics],
                "reads": [r.redacted(redact) for r in self.reads],
                "tallies": [t.redacted(redact) for t in self.tallies],
                "refusal": redact(self.refusal),
            }
        )


__all__ = [
    "UNCHECKED_PROSE",
    "ListedFact",
    "SavedSetFact",
    "SourceFact",
    "StepFact",
    "StrategyLinkFact",
    "TurnFacts",
    "UnsavedSetFact",
    "counted",
]
