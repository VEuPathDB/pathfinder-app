"""The Lead's typed reply and the reconciliation that holds it against the
record of the turn it answers."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Annotated, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field
from pydantic_ai import RunContext

from strategist.ai.lead.card_reply import PROSE_MAX_CHARS, REPLY_NOTE
from strategist.ai.lead.contract_messages import (
    eda_criterion_not_built_message,
    off_topic_essay_message,
    unsaved_controls_message,
)
from strategist.ai.lead.deps import LeadDeps
from strategist.ai.lead.limit_messages import (
    unfollowed_reach_message,
    unmet_requirement_message,
)
from strategist.ai.lead.turn_record import TurnRecord
from strategist.ai.lead.verdict_claims import open_value_in_prose
from strategist.domain.clipped import list_clipped_to, text_clipped_to
from strategist.domain.refusal import Check, Problem, Problems, RefusalKey
from strategist.domain.strategy.questions import AskedQuestion
from strategist.platform.refusals import TURN_REFUSALS_PER_RULE, last_answer

LeadTurnState = Literal["await_user", "complete"]

# An out-of-scope reply is a redirect, and a redirect is two sentences.
OFF_TOPIC_REPLY_MAX_CHARS = 400
_ASKED_LIMIT = 8

CONTRACT_HEADING = "This reply does not match what the turn did:"


class LeadResponse(CamelModel):
    """The Lead's final reply. ``next_state`` says whether the turn waits on the
    user; ``prose`` is the note beside the facts the product renders, written
    last so it streams after the fields the contract reads first."""

    next_state: LeadTurnState = "await_user"
    asked_questions: Annotated[list[AskedQuestion], list_clipped_to(_ASKED_LIMIT)] = (
        Field(
            default_factory=list,
            description=(
                "One entry per question this reply asks the user, carrying the "
                "value you recommend for it and the dimension it decides. A "
                "question you ask in prose and leave out of here is one the next "
                "turn has to ask again."
            ),
        )
    )
    prose: Annotated[str, text_clipped_to(PROSE_MAX_CHARS)] = Field(
        description=(
            f"User-facing reply for this turn. Plain markdown. {REPLY_NOTE} "
            "Do NOT include sub-agent log noise - synthesize from the Ledger."
        ),
    )


MismatchKind = Literal[
    "unbuilt_eda_criterion",
    "open_value_in_prose",
    "unsaved_controls",
    "off_topic_essay",
    "unfollowed_reach",
    "unmet_requirement",
]


class Mismatch(CamelModel):
    """One way the reply and the record disagree, and the sentence that says so."""

    model_config = ConfigDict(frozen=True)

    kind: MismatchKind
    sentence: str


def _unbuilt_eda_criterion(report: LeadResponse, record: TurnRecord) -> str | None:
    """Only the EDA tools build a criterion waiting for its analysis."""
    del report
    if not record.turn_builds or record.eda_criterion_pending is None:
        return None
    if record.ends_on_a_card and record.eda_workflow_started:
        return None
    return eda_criterion_not_built_message(record.eda_criterion_pending)


def _open_value_in_prose(report: LeadResponse, record: TurnRecord) -> str | None:
    """A value the frame leaves open is asked on the question card."""
    del report
    return open_value_in_prose(record)


def _unsaved_controls(report: LeadResponse, record: TurnRecord) -> str | None:
    """Controls the message names are saved as a control set, or asked about."""
    named = record.named_controls
    if named is None or not (named.positive_ids or named.negative_ids):
        return None
    if record.created_control_sets:
        return None
    if report.asked_questions or record.ends_on_a_card:
        return None
    return unsaved_controls_message(len(named.positive_ids), len(named.negative_ids))


def off_topic_essay(prose: str, *, off_topic: bool) -> str | None:
    if not off_topic or len(prose) <= OFF_TOPIC_REPLY_MAX_CHARS:
        return None
    return off_topic_essay_message(OFF_TOPIC_REPLY_MAX_CHARS)


def _off_topic_essay(report: LeadResponse, record: TurnRecord) -> str | None:
    return off_topic_essay(report.prose, off_topic=record.off_topic)


def _unfollowed_reach(report: LeadResponse, record: TurnRecord) -> str | None:
    reach = record.unfollowed_reach
    if reach is None or report.asked_questions or record.ends_on_a_card:
        return None
    return unfollowed_reach_message(
        reach, [t.path for t in record.facts.tallies if t.path is not None]
    )


def _unmet_requirement(report: LeadResponse, record: TurnRecord) -> str | None:
    unmet = record.unmet_requirements
    if not unmet or report.next_state != "complete":
        return None
    return unmet_requirement_message(unmet)


type _Rule = tuple[MismatchKind, Callable[[LeadResponse, TurnRecord], str | None]]

_PROSE_RULES: frozenset[MismatchKind] = frozenset({"off_topic_essay"})

_RULES: tuple[_Rule, ...] = (
    ("unbuilt_eda_criterion", _unbuilt_eda_criterion),
    ("open_value_in_prose", _open_value_in_prose),
    ("unsaved_controls", _unsaved_controls),
    ("off_topic_essay", _off_topic_essay),
    ("unfollowed_reach", _unfollowed_reach),
    ("unmet_requirement", _unmet_requirement),
)


def _problems(mismatches: Sequence[Mismatch]) -> Problems:
    return Problems(
        found=tuple(
            Problem(key=RefusalKey(check=Check(m.kind)), sentence=m.sentence)
            for m in mismatches
        )
    )


def correct_once(
    ctx: RunContext[LeadDeps], mismatches: Sequence[Mismatch]
) -> list[Mismatch]:
    markers = ctx.deps.state.turn_markers
    charge = markers.answer_ledger.charge(_problems(mismatches), TURN_REFUSALS_PER_RULE)
    refused = set(charge.refused.keys())
    if refused and not last_answer(ctx):
        markers.answer_ledger = charge.ledger
        return [m for m in mismatches if RefusalKey(check=Check(m.kind)) in refused]
    if mismatches:
        markers.unchecked_reply = True
    return []


def correction_for(mismatches: Sequence[Mismatch]) -> str:
    """The one correction that lists every mismatch under one heading."""
    return "\n\n".join([CONTRACT_HEADING, *(m.sentence for m in mismatches)])
