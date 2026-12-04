"""The facts a turn shows beside the Lead's reply: the strategy's steps and
values, what the check measured, and what the turn saved or was refused."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from assistant_core.platform.pydantic_base import CamelModel, computed
from pydantic import ConfigDict, Field, ValidationInfo, field_validator

from strategist.domain.caveat_rows import drawn_by_a_row, sampled_column
from strategist.domain.caveats import Caveat, Gap
from strategist.domain.column_fit import ColumnFit
from strategist.domain.comparison_facts import ComparisonFact
from strategist.domain.control_result_facts import ControlResultFact
from strategist.domain.count_words import counted
from strategist.domain.last_change import LastChange
from strategist.domain.membership_facts import MembershipFact
from strategist.domain.named_value import named_value
from strategist.domain.read_facts import ReadFact
from strategist.domain.record_facts import ListedFact, SourceFact
from strategist.domain.removal_facts import RemovalFact
from strategist.domain.statistic_facts import StatisticFact
from strategist.domain.strategy.operational_spec import ValueSource
from strategist.domain.strategy.operator_reads import OperatorSource
from strategist.domain.tally_facts import TallyFact
from strategist.domain.value_caveats import ValueCaveat

type SavedKind = Literal["gene_set", "control_set"]
type RetiredState = Literal["withdrawn", "replaced"]


def _counted(count: int | None, noun: str) -> str:
    return "count not available" if count is None else counted(count, noun)


def _with_before(count: int | None, before: int | None, noun: str) -> str:
    if before is None:
        return _counted(count, noun)
    return f"{_counted(count, noun)}, {_counted(before, noun)} before this turn's edit"


class ParameterFact(CamelModel):
    """One bound value of a step and who set it. ``name`` is the wire name the
    facts part does not show; ``notes`` are a default or chosen value's
    measurement clauses and a card value's option label."""

    model_config = ConfigDict(frozen=True)

    name: str
    display_name: str
    value: str
    label: str = ""
    source: ValueSource
    notes: list[str] = Field(default_factory=list)
    picks: int = 1
    expression: str = ""

    @field_validator("label", mode="after")
    @classmethod
    def _a_label_adds_to_the_value(cls, label: str, info: ValidationInfo) -> str:
        """A label that repeats the value names nothing more."""
        return "" if label == info.data.get("value") else label

    def shown(self) -> str:
        """The value with its label."""
        return f"{self.value} ({self.label})" if self.label else self.value

    def lines(self) -> list[str]:
        return [named_value(self.display_name, self.shown()), *self.notes]

    def redacted(self, redact: Callable[[str], str]) -> ParameterFact:
        return self.model_copy(
            update={
                "value": redact(self.value),
                "label": redact(self.label),
                "notes": [redact(note) for note in self.notes],
                "expression": redact(self.expression),
            }
        )


_OPERATOR_SET_BY: dict[OperatorSource, str] = {
    "stated": "operator stated by the researcher",
    "card": "operator picked by the researcher on a card",
    "chosen": "operator chosen by the assistant",
}


class StepFact(CamelModel):
    """One step of the strategy, or of the draft while nothing is built.

    ``step_id`` names the step or the criterion; the facts part does not show it.
    """

    model_config = ConfigDict(frozen=True)

    step_id: str
    display_name: str
    operator: str | None = None
    operator_source: OperatorSource | None = None
    count: int | None = None
    # Why the step runs its search, as its recorded reason reads.
    reason: str = ""
    also_considered: list[str] = Field(default_factory=list)
    parameters: list[ParameterFact] = Field(default_factory=list)
    # What the site answered when it refused the step, whole.
    error: str = ""
    # The count the step held before this turn's first edit of it.
    count_before: int | None = None
    removals: list[RemovalFact] = Field(default_factory=list)
    record_noun: str = "gene"

    def lines(self) -> list[str]:
        title = (
            f"{self.operator} {self.display_name}"
            if self.operator
            else self.display_name
        )
        if self.operator_source is not None:
            title = f"{title} ({_OPERATOR_SET_BY[self.operator_source]})"
        return [
            f"{title}: {_with_before(self.count, self.count_before, self.record_noun)}",
            *(removal.line(self.record_noun) for removal in self.removals),
            *([self.reason] if self.reason else []),
            *(
                [f"Also considered: {', '.join(self.also_considered)}"]
                if self.also_considered
                else []
            ),
            *(line for p in self.parameters for line in p.lines()),
            *([self.error] if self.error else []),
        ]

    def redacted(self, redact: Callable[[str], str]) -> StepFact:
        return self.model_copy(
            update={
                "display_name": redact(self.display_name),
                "reason": redact(self.reason),
                "also_considered": [redact(name) for name in self.also_considered],
                "parameters": [p.redacted(redact) for p in self.parameters],
                "error": redact(self.error),
                "removals": [
                    r.model_copy(update={"input_name": redact(r.input_name)})
                    for r in self.removals
                ],
            }
        )


class RetiredFact(CamelModel):
    """A requirement the researcher withdrew or an answer replaced."""

    model_config = ConfigDict(frozen=True)

    requirement: str
    state: RetiredState
    replaced_by: str = ""

    @computed
    def sentence(self) -> str:
        if self.state == "replaced" and self.replaced_by:
            return f"'{self.requirement}' is replaced by {self.replaced_by}"
        return f"'{self.requirement}' is withdrawn"

    def redacted(self, redact: Callable[[str], str]) -> RetiredFact:
        return self.model_copy(
            update={
                "requirement": redact(self.requirement),
                "replaced_by": redact(self.replaced_by),
            }
        )


class SavedSetFact(CamelModel):
    """A gene set or a control set this conversation saved on this turn."""

    model_config = ConfigDict(frozen=True)

    kind: SavedKind
    name: str
    count: int | None = None
    record_noun: str = "gene"

    def line(self) -> str:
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
UNVERIFIED_BUILD = "Nothing verified the change this turn made to the strategy."


class TurnFacts(CamelModel):
    """Everything a turn shows beside its reply. A comparison on its card,
    ``statistics`` and ``tallies`` alone make no facts part: their cards show
    them."""

    model_config = ConfigDict(frozen=True)

    record_noun: str = "gene"
    steps: list[StepFact] = Field(default_factory=list)
    # True while the steps are the draft's criteria and nothing is built.
    draft: bool = False
    root_count: int | None = None
    # The root's count before this turn's first edit.
    root_count_before: int | None = None
    # The strategy's most recent change, made by this turn or an earlier one.
    last_change: LastChange | None = None
    # The titles of the steps this turn deleted.
    removed: list[str] = Field(default_factory=list)
    strategy_link: StrategyLinkFact | None = None
    caveats: list[Caveat] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)
    column_fits: list[ColumnFit] = Field(default_factory=list)
    retired: list[RetiredFact] = Field(default_factory=list)
    saved: list[SavedSetFact] = Field(default_factory=list)
    unsaved: UnsavedSetFact | None = None
    control_results: list[ControlResultFact] = Field(default_factory=list)
    # What the turn's reads returned, each under the step it was read from.
    sources: list[SourceFact] = Field(default_factory=list)
    # The ids each listing of this turn returned, under the step it listed.
    listed: list[ListedFact] = Field(default_factory=list)
    # The genes the message names that the site resolved to its records.
    named_genes: list[SourceFact] = Field(default_factory=list)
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
    stopped_check: str = ""
    failed_check: str = ""
    refusal: str = ""
    unchecked: str = ""
    unverified: str = ""

    @field_validator("caveats", mode="after")
    @classmethod
    def _one_drawer_per_measurement(
        cls, caveats: list[Caveat], info: ValidationInfo
    ) -> list[Caveat]:
        """A measurement a step row shows as a note is no caveat as well."""
        steps: list[StepFact] = info.data.get("steps", [])
        noted = {
            (step.step_id, p.display_name)
            for step in steps
            for p in step.parameters
            if p.notes
        }
        return [c for c in caveats if not drawn_by_a_row(c, noted)]

    @field_validator("column_fits", mode="after")
    @classmethod
    def _one_row_per_column(
        cls, fits: list[ColumnFit], info: ValidationInfo
    ) -> list[ColumnFit]:
        """A column is one row: its latest read, and none when a caveat shows it."""
        caveats: list[Caveat] = info.data.get("caveats", [])
        drawn = {key for c in caveats if (key := sampled_column(c)) is not None}
        latest = {fit.column_key: fit for fit in fits}
        return [fit for key, fit in latest.items() if key not in drawn]

    def empty(self) -> bool:
        return not any(
            (
                self.steps,
                self.removed,
                self.strategy_link,
                self.caveats,
                self.gaps,
                self.column_fits,
                self.retired,
                self.saved,
                self.unsaved,
                self.control_results,
                self.sources,
                self.listed,
                self.named_genes,
                self.memberships,
                self.reads,
                [c for c in self.comparisons if not c.on_its_card],
                self.stopped_check,
                self.failed_check,
                self.refusal,
                self.unchecked,
                self.unverified,
            )
        )

    def strategy_url(self) -> str | None:
        return None if self.strategy_link is None else self.strategy_link.url

    def step(self, step_id: str) -> StepFact | None:
        """The step or criterion of that id, or None."""
        return next((s for s in self.steps if s.step_id == step_id), None)

    def _listed_records(self) -> list[SourceFact]:
        """The ids this turn's listings returned, then those its membership
        checks asked about, each with its page."""
        records = [
            *(r for fact in self.listed for r in fact.records),
            *(r for m in self.memberships for r in m.records),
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
        genes the message names, this turn's listings, then the records shown
        before. The first record of an id renders."""
        read = [s for s in (*self.sources, *self.named_genes) if s.record_id]
        return [*read, *self._listed_records(), *self.shown_before]

    def lines(self) -> list[str]:
        """Every line the facts part shows, in the order it shows them, a row
        for each compared variant and each statistic, which their cards draw."""
        noun = self.record_noun
        root = (
            []
            if self.root_count is None
            else [
                f"Result: {_with_before(self.root_count, self.root_count_before, noun)}"
            ]
        )
        return [
            *(line for step in self.steps for line in self._step_rows(step)),
            *root,
            *([] if self.last_change is None else [self.last_change.line(noun)]),
            *(f"Removed {title}" for title in self.removed),
            *([] if (url := self.strategy_url()) is None else [url]),
            *(caveat.sentence for caveat in self.caveats),
            *(gap.sentence for gap in self.gaps),
            *(fit.sentence for fit in self.column_fits),
            *(retired.sentence for retired in self.retired),
            *(saved.line() for saved in self.saved),
            *([] if self.unsaved is None else [self.unsaved.sentence]),
            *(result.sentence for result in self.control_results),
            *(v.row(noun) for c in self.comparisons for v in c.variants),
            *(line for m in self.memberships for line in m.lines()),
            *(line for s in self.statistics for line in s.lines()),
            *(line for a in self.reads for line in a.lines()),
            *(line for t in self.tallies for line in t.lines(self.result_step_id)),
            *(s.line() for s in self.sources if not s.step_id),
            *(f"Named in the message: {gene.described()}" for gene in self.named_genes),
            *([self.stopped_check] if self.stopped_check else []),
            *([self.failed_check] if self.failed_check else []),
            *([self.refusal] if self.refusal else []),
            *([self.unverified] if self.unverified else []),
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

    def carries(self, caveat: ValueCaveat) -> bool:
        """Whether a step row shows this value with who set it and its measurement."""
        return any(
            step.step_id == caveat.criterion_id
            and p.display_name == caveat.param_display_name
            and p.source == caveat.source
            and p.notes
            for step in self.steps
            for p in step.parameters
        )

    def redacted(self, redact: Callable[[str], str]) -> TurnFacts:
        return self.model_copy(
            update={
                "steps": [step.redacted(redact) for step in self.steps],
                "last_change": self.last_change and self.last_change.redacted(redact),
                "removed": [redact(title) for title in self.removed],
                "strategy_link": self.strategy_link
                and self.strategy_link.redacted(redact),
                "caveats": [caveat.redacted(redact) for caveat in self.caveats],
                "gaps": [gap.redacted(redact) for gap in self.gaps],
                "column_fits": [
                    fit.model_copy(
                        update={
                            "criterion_text": redact(fit.criterion_text),
                            "display_name": redact(fit.display_name),
                            "bound_value": redact(fit.bound_value),
                        }
                    )
                    for fit in self.column_fits
                ],
                "retired": [retired.redacted(redact) for retired in self.retired],
                "saved": [saved.redacted(redact) for saved in self.saved],
                "control_results": [
                    result.redacted(redact) for result in self.control_results
                ],
                "sources": [source.redacted(redact) for source in self.sources],
                "listed": [listed.redacted(redact) for listed in self.listed],
                "named_genes": [gene.redacted(redact) for gene in self.named_genes],
                "shown_before": [s.redacted(redact) for s in self.shown_before],
                "comparisons": [c.redacted(redact) for c in self.comparisons],
                "memberships": [m.redacted(redact) for m in self.memberships],
                "statistics": [s.redacted(redact) for s in self.statistics],
                "reads": [r.redacted(redact) for r in self.reads],
                "tallies": [t.redacted(redact) for t in self.tallies],
                "stopped_check": redact(self.stopped_check),
                "failed_check": redact(self.failed_check),
                "refusal": redact(self.refusal),
            }
        )


__all__ = [
    "UNCHECKED_PROSE",
    "UNVERIFIED_BUILD",
    "ListedFact",
    "ParameterFact",
    "RetiredFact",
    "SavedSetFact",
    "SourceFact",
    "StepFact",
    "StrategyLinkFact",
    "TurnFacts",
    "UnsavedSetFact",
    "counted",
]
