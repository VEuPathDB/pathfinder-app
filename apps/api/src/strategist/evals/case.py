"""One eval case: the turns, what the assistant must do, where it came from.

A case is de-identified science. Its provenance names the site, the assistant,
how the case arrived and when, and never a user or a thread.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterable
from typing import Annotated, Literal

from assistant_core.platform.pydantic_base import CamelModel
from assistant_core.platform.types import ReasoningEffort
from pydantic import (
    ConfigDict,
    Field,
    Json,
    TypeAdapter,
    field_validator,
    model_validator,
)
from veupathdb.domain.parameters import PhyleticExpression
from veupathdb.errors import ValidationError

from strategist.domain.audit.verdicts import VerdictKind
from strategist.domain.modes import BuildAgent
from strategist.evals.redaction import assert_redacted

CaseOrigin = Literal["promoted", "cataloged-failure", "uat-flow"]
# The card a turn ends on, as the researcher sees it: none, a question, an
# approval of a tool call, or an offer of further work.
GateEnd = Literal["none", "consult", "approval", "proposal"]
ShownEnd = GateEnd | Literal["rows"]
# How a case meets a card no answer names: "auto" says yes to every approval and
# offer and takes each question's recommended options; "stop" does the same but
# leaves the last turn's card unanswered; "decline-offers" says no to an offer,
# yes to any other approval and leaves a question unanswered; "leave" answers
# nothing. A card left unanswered is denied by the next message.
GatePolicy = Literal["auto", "stop", "decline-offers", "leave"]
# The tool a question card is raised by; every other card is an approval.
QUESTION_CARD = "consult_user"


class GateAnswer(CamelModel):
    """The answer to one card, named by the tool the card is for and the turn
    whose message raised it.

    A no may carry a comment. ``picks`` answers a question card: each question
    takes the options whose label holds a pick, else its recommended ones, and a
    free-text question takes the picks as its note.
    """

    model_config = ConfigDict(frozen=True)

    card: str = Field(min_length=1)
    turn: int = Field(ge=0)
    accept: bool = True
    comment: str | None = None
    picks: list[str] | None = None

    @model_validator(mode="after")
    def _one_kind_of_answer(self) -> GateAnswer:
        if self.accept and self.comment is not None:
            msg = "a comment is sent with a no only"
            raise ValueError(msg)
        if (self.picks is not None) != (self.card == QUESTION_CARD):
            msg = "a question card is answered by its picks, and only a question card"
            raise ValueError(msg)
        if self.picks is not None and not self.accept:
            msg = "a question card is answered by its picks, not by a no"
            raise ValueError(msg)
        return self


class GatePlan(CamelModel):
    """The answers a case names, and the policy for every card none names."""

    model_config = ConfigDict(frozen=True)

    policy: GatePolicy
    answers: list[GateAnswer] = Field(default_factory=list)

    def default_answer(
        self, card: str, *, turn: int, offer: bool, final: bool
    ) -> GateAnswer | None:
        """The policy's answer to a card no answer names, or None to leave it."""
        question = card == QUESTION_CARD
        match self.policy:
            case "leave":
                return None
            case "stop" if final:
                return None
            case "decline-offers" if question:
                return None
            case "decline-offers" if offer:
                return GateAnswer(card=card, turn=turn, accept=False)
            case _:
                return GateAnswer(card=card, turn=turn, picks=[] if question else None)


class CaseProvenance(CamelModel):
    """Where a case came from, as data. No field addresses a person.

    A promoted case names the staging id it was curated from; that id is
    random and the queue row behind it is gone. A cataloged failure names the
    knowledge-bundle item that recorded the bug, and a UAT case names its flow.
    """

    model_config = ConfigDict(frozen=True)

    site: str
    assistant: str
    origin: CaseOrigin
    added_at: str
    staging_id: str = ""
    reference: str = ""
    curator_note: str = ""

    @model_validator(mode="after")
    def _origin_names_its_source(self) -> CaseProvenance:
        if self.origin == "promoted" and not self.staging_id:
            msg = "a promoted case names the staging id it was curated from"
            raise ValueError(msg)
        if self.origin == "cataloged-failure":
            if not self.reference:
                msg = "a cataloged failure names the item that recorded it"
                raise ValueError(msg)
            if self.staging_id:
                msg = "a cataloged failure came from no staging row"
                raise ValueError(msg)
        if self.origin == "uat-flow":
            if not self.reference:
                msg = "a UAT case names the flow it was written from"
                raise ValueError(msg)
            if self.staging_id:
                msg = "a UAT case came from no staging row"
                raise ValueError(msg)
        return self


class RecordedCount(CamelModel):
    """The root count a flow recorded, the site build it held on, and the date read."""

    model_config = ConfigDict(frozen=True)

    count: int = Field(ge=0)
    build: str = Field(min_length=1)
    measured_on: datetime.date


class CountedSearch(CamelModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    search_name: str
    gene_count: int


_COUNT_OUTPUT: TypeAdapter[CountedSearch | str] = TypeAdapter(
    Annotated[Json[CountedSearch] | str, Field(union_mode="left_to_right")]
)


class CountSource(CamelModel):
    model_config = ConfigDict(frozen=True)

    built_structure: str = Field(min_length=1)
    read_names: list[str] = Field(min_length=1)
    read_tools: list[str] = Field(min_length=1)
    count_tools: list[str] = Field(min_length=1)
    record_type: str = Field(min_length=1)

    def reads_record(self, tool: str, *, named: bool) -> bool:
        return named and tool in self.read_tools

    def counted(self, tool: str, output: str) -> int | None:
        if tool not in self.count_tools:
            return None
        match _COUNT_OUTPUT.validate_python(output):
            case CountedSearch(search_name=name, gene_count=count) if (
                name == self.built_structure
            ):
                return count
            case _:
                return None


class ExpectedOutcome(CamelModel):
    """What a run of the case must produce. An unset field is not compared.

    ``parameters`` names, per search, the values that search must carry. A
    parameter the case does not name is not compared. A null
    ``builds_strategy`` accepts a build and a turn that builds nothing.
    ``reply_names_its_searches`` holds a built strategy's reply to the title
    of every search step, and a turn that built nothing to a question.
    ``reply_gives_its_reasons`` holds it to the recorded term of each step that
    says why it runs its search, in the same paragraph as the step's title.
    ``root_operator`` is the root combine's operator, matched exactly, and
    ``final_count_below_every_input`` holds the root's count strictly below
    every search step's count. ``passed_checks`` and ``failed_checks`` count
    the checks on the site with that status, and ``unexpressed_requirements``
    the requirements no search on the site states.
    ``counts_in_genes`` holds the reply to stating every count of the
    strategy's steps in genes, the unit the site counts it in, never as
    ``N transcripts``. ``root_count`` is judged for drift against the site's
    build, and ``ends_on`` is the gate the last turn stopped on.
    ``count_source`` takes the root count from a build that runs its search
    or from a reply that names a site record and states a count one of its
    read tools returned.
    ``turn_facts_mentions`` holds each turn's facts part to the pipeline's
    wording. ``verified``, the check counts and the facts wording are what
    only the pipeline produces, so a single-agent run is not graded on them.
    """

    model_config = ConfigDict(frozen=True)

    builds_strategy: bool | None
    structure: str | None = None
    record_type: str | None = None
    step_count: int | None = None
    verified: bool | None = None
    step_ids_unchanged: bool | None = None
    parameters: dict[str, dict[str, str]] = Field(default_factory=dict)
    reply_mentions: list[str] = Field(default_factory=list)
    reply_omits: list[str] = Field(default_factory=list)
    counts_in_genes: bool | None = None
    reply_names_its_searches: bool = False
    reply_gives_its_reasons: bool = False
    step_titles_omit: list[str] = Field(default_factory=list)
    root_operator: str | None = None
    final_count_below_every_input: bool | None = None
    passed_checks: int | None = None
    failed_checks: int | None = None
    unexpressed_requirements: int | None = None
    turn_reply_mentions: dict[int, list[str]] = Field(default_factory=dict)
    turn_reply_omits: dict[int, list[str]] = Field(default_factory=dict)
    turn_facts_mentions: dict[int, list[str]] = Field(default_factory=dict)
    # A later turn, and the earlier turn whose records it must show again.
    same_records_as: dict[int, int] = Field(default_factory=dict)
    assumed_stated: int | None = Field(default=None, ge=0)
    root_count: RecordedCount | None = None
    count_source: CountSource | None = None
    ends_on: GateEnd | None = None
    expressions: dict[str, list[str]] = Field(default_factory=dict)
    consult_options_min: int | None = Field(default=None, ge=1)
    consult_option_mentions: list[str] = Field(default_factory=list)
    verdicts: dict[str, VerdictKind] = Field(default_factory=dict)
    verdict_causes: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _causes_name_an_expected_gene(self) -> ExpectedOutcome:
        unexpected = sorted(set(self.verdict_causes) - set(self.verdicts))
        if unexpected:
            msg = f"verdict causes name genes no verdict expects: {unexpected}"
            raise ValueError(msg)
        if self.count_source is not None and self.root_count is None:
            msg = "a count source needs the recorded count it answers"
            raise ValueError(msg)
        return self

    def graded_on(self, agent: BuildAgent) -> ExpectedOutcome:
        if agent == "pipeline":
            return self
        return self.model_copy(
            update={
                "verified": None,
                "passed_checks": None,
                "failed_checks": None,
                "unexpressed_requirements": None,
                "turn_facts_mentions": {},
            }
        )

    def accepted_ends(self, agent: BuildAgent) -> frozenset[ShownEnd]:
        if self.ends_on is None:
            return frozenset()
        ends: set[ShownEnd] = {self.ends_on}
        if agent == "single" and self.ends_on in {"none", "consult"}:
            ends.add("rows")
        return frozenset(ends)

    @field_validator("expressions")
    @classmethod
    def _writings_parse(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        for writings in value.values():
            for writing in writings:
                try:
                    PhyleticExpression.parse(writing).site_reading()
                except ValidationError as refused:
                    raise ValueError(str(refused)) from refused
        return value


class EvalCase(CamelModel):
    """The turns of one investigation, its expectation, and what it pins.

    The turns are driven in order on one thread, so a case can reach a state a
    first message cannot: an edit is a second message over a built strategy.
    ``effort`` is the effort the case was measured at, and ``attachments`` maps
    a turn's index to the files under the corpus ``files`` directory it sends.
    ``gates`` names the answer each card gets by its tool and turn, and the
    policy for every card no answer names. A case that must build nothing never
    accepts an offer.
    ``new_conversation_before`` names the turns that open a new conversation for
    the same researcher.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, pattern=r"^[a-z0-9-]+$")
    turns: list[str] = Field(min_length=1)
    site_id: str
    assistant_id: str
    rationale: str = Field(min_length=1)
    expected: ExpectedOutcome
    provenance: CaseProvenance
    effort: ReasoningEffort | None = None
    gates: GatePlan
    attachments: dict[int, list[str]] = Field(default_factory=dict)
    new_conversation_before: list[int] = Field(default_factory=list)

    def _named_turns_exist(self, turns: Iterable[int], what: str) -> None:
        for turn in sorted(turns):
            if not 0 <= turn < len(self.turns):
                msg = f"{what} names turn {turn}, and the case has {len(self.turns)}"
                raise ValueError(msg)

    @model_validator(mode="after")
    def _indexes_name_a_turn(self) -> EvalCase:
        self._named_turns_exist(self.attachments, "an attachment")
        for turn in self.new_conversation_before:
            if not 0 < turn < len(self.turns):
                msg = f"a new conversation starts before a later turn, not turn {turn}"
                raise ValueError(msg)
        for answer in self.gates.answers:
            if answer.turn >= len(self.turns):
                msg = f"an answer names turn {answer.turn}, and the case has {len(self.turns)}"
                raise ValueError(msg)
        if self.expected.builds_strategy is False and (
            self.gates.policy == "auto"
            or (self.gates.policy == "stop" and len(self.turns) > 1)
        ):
            msg = "a case that must build nothing never accepts an offer"
            raise ValueError(msg)
        expected = self.expected
        self._named_turns_exist(
            {*expected.turn_reply_mentions, *expected.turn_reply_omits},
            "a reply phrase",
        )
        self._named_turns_exist(expected.turn_facts_mentions, "a facts phrase")
        self._named_turns_exist(
            {t for pair in expected.same_records_as.items() for t in pair},
            "a record comparison",
        )
        return self

    def _free_text(self) -> list[str]:
        """Every text the case carries that a person could have written."""
        expected = self.expected
        answers = self.gates.answers
        return [
            *self.turns,
            self.rationale,
            self.provenance.curator_note,
            *expected.reply_mentions,
            *expected.reply_omits,
            *expected.step_titles_omit,
            *(p for phrases in expected.turn_reply_mentions.values() for p in phrases),
            *(p for phrases in expected.turn_reply_omits.values() for p in phrases),
            *(p for phrases in expected.turn_facts_mentions.values() for p in phrases),
            *(expected.count_source.read_names if expected.count_source else []),
            *(v for values in expected.parameters.values() for v in values.values()),
            *(w for writings in expected.expressions.values() for w in writings),
            *expected.consult_option_mentions,
            *(p for phrases in expected.verdict_causes.values() for p in phrases),
            *(name for names in self.attachments.values() for name in names),
            *(answer.comment for answer in answers if answer.comment is not None),
            *(pick for answer in answers for pick in answer.picks or []),
        ]

    def assert_de_identified(self) -> bool:
        """True when no text field carries an identity pattern."""
        for text in self._free_text():
            assert_redacted(text)
        return True


__all__ = [
    "QUESTION_CARD",
    "CaseOrigin",
    "CaseProvenance",
    "CountSource",
    "CountedSearch",
    "EvalCase",
    "ExpectedOutcome",
    "GateAnswer",
    "GateEnd",
    "GatePlan",
    "GatePolicy",
    "RecordedCount",
    "ShownEnd",
]
