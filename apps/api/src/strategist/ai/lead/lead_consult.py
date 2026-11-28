"""The Lead's consult tool, the card a question becomes, and what an answer binds."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from types import MappingProxyType

from assistant_core.graph.tool_summary import with_summary
from assistant_core.graph.turn_state import UserQuestionAnswer
from pydantic import Field
from pydantic_ai import ModelRetry, RunContext
from pydantic_ai.messages import ToolReturn
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.graph.state import PipelineState
from strategist.ai.graph.thread_requirements import ThreadRequirements
from strategist.ai.lead.answers_text import answers_text
from strategist.ai.lead.card_question import CardQuestion
from strategist.ai.lead.card_reply import CardReply
from strategist.ai.lead.card_sheets import (
    card_sheets,
    mappings_the_plan_left,
    picks_on_unread_sheets,
    picks_that_are_no_value,
)
from strategist.ai.lead.readings import picks_their_criteria_refuse, refused_picks
from strategist.ai.lead.recorded_cards import answered_on_the_card, the_card_asked
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.domain.clipped import clipped_text
from strategist.domain.strategy.card_answers import (
    spec_bound_by_card,
    spec_reshaped_by_card,
    spec_with_reading,
)
from strategist.domain.strategy.constraints import (
    MANY_VALUED_KINDS,
    STRATEGY_SCOPES,
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.organism_picks import organism_restatements
from strategist.domain.strategy.question_options import (
    Keep,
    MapByOrthology,
    PickClass,
    PickTail,
    ReadGenomes,
    SaveComputedGroups,
    SetOperator,
    SetOrganism,
    SetValues,
    TypedOption,
    Withdraw,
)
from strategist.domain.strategy.questions import (
    AskedQuestion,
    OpenQuestion,
    requirement_choices,
)
from strategist.domain.strategy.readings import ReadingChooser, ReadValues
from strategist.domain.strategy.requirement_reports import (
    numbered_requirements,
    unlisted_numbers_sentence,
)

_NO_STAND_INS: Mapping[str, Sequence[str]] = MappingProxyType({})


class CardAnswer(UserQuestionAnswer):
    refused: list[str] = Field(default_factory=list)


def card_stand_ins(
    questions: Sequence[CardQuestion], requirements: Sequence[Constraint]
) -> dict[str, list[str]]:
    numbered = numbered_requirements(requirements)
    named = [n for q in questions for n in q.replaces]
    unlisted = unlisted_numbers_sentence("replaces", named, requirements)
    if unlisted is not None:
        msg = f"{unlisted} Name only those."
        raise ModelRetry(msg)
    scopes = [n for n in named if numbered[n].kind in STRATEGY_SCOPES]
    if scopes:
        msg = (
            f"replaces names {scopes}, an organism or a record type every search "
            f"runs in, which no stand-in takes the place of. Leave them out."
        )
        raise ModelRetry(msg)
    return {
        q.prompt: [numbered[n].id for n in q.replaces] for q in questions if q.replaces
    }


async def consult_can_ask(
    ctx: RunContext[LeadDeps], questions: list[CardQuestion], *, reply: CardReply
) -> None:
    del reply
    domain = ctx.deps.state.domain
    spec = domain.operational_spec
    links = {
        c.id: [link.requirement for link in c.answers]
        for c in ([] if spec is None else spec.criteria)
    }
    drops = [
        why
        for q in questions
        for why in q.recommended_drops(domain.requirements, links)
    ]
    if drops:
        raise ModelRetry(" ".join(drops))
    cards = ctx.deps.state.turn_markers.card_stand_ins
    call = ctx.tool_call_id or ""
    if call not in cards:
        cards[call] = card_stand_ins(questions, ctx.deps.state.domain.requirements)


def _name_the_organism(
    state: PipelineState,
    named: SetOrganism,
    option_id: str,
    sheets: Mapping[str, Sequence[ParameterInfo]],
) -> None:
    domain = state.domain
    asked = [c for c in domain.requirements if c.id == named.constraint_id]
    domain.name_organism(named.constraint_id, named.organism)
    spec = domain.operational_spec
    if spec is None:
        return
    for values in organism_restatements(
        spec, asked, domain.organism_picks, named.organism
    ):
        spec = spec_bound_by_card(
            spec,
            values,
            option_id=option_id,
            sheets=sheets,
            expressions=domain.built_expressions,
        )
    domain.operational_spec = spec


def _apply(
    state: PipelineState,
    option: TypedOption,
    sheets: Mapping[str, Sequence[ParameterInfo]],
) -> None:
    domain = state.domain
    spec = domain.operational_spec
    match option.binding:
        case SetValues() as values if spec is not None:
            domain.operational_spec = spec_bound_by_card(
                spec,
                values,
                option_id=option.id,
                sheets=sheets,
                expressions=domain.built_expressions,
            )
        case ReadValues() as read if spec is not None:
            values = SetValues(criterion_id=read.criterion_id, params=read.params)
            bound = spec_bound_by_card(
                spec,
                values,
                option_id=option.id,
                sheets=sheets,
                expressions=domain.built_expressions,
            )
            domain.operational_spec = spec_with_reading(
                bound,
                read.criterion_id,
                read.accepted(ReadingChooser.RESEARCHER_ON_A_CARD),
            )
        case Withdraw(constraint_id=withdrawn):
            domain.withdraw(c for c in domain.requirements if c.id == withdrawn)
        case SaveComputedGroups(handle=handle, save=True):
            state.turn_markers.saves_asked.append(handle)
        case SetOperator() | ReadGenomes() | MapByOrthology() if spec is not None:
            domain.operational_spec = spec_reshaped_by_card(
                spec, option, sheets, domain.requirements
            )
        case SetOrganism() as named:
            _name_the_organism(state, named, option.id, sheets)
        case PickTail() as pick:
            domain.hold_tail_pick(option.label, pick)
        case (
            SetValues()
            | ReadValues()
            | Keep()
            | SaveComputedGroups()
            | SetOperator()
            | MapByOrthology()
            | ReadGenomes()
            | PickClass()
        ):
            pass


_LABEL_LIMIT = 120


def _picked_reading(
    prompt: str, picked: Sequence[str], dimension: ConstraintKind
) -> Constraint | None:
    if not picked:
        return None
    stated = "; ".join(picked)
    return Constraint(
        kind=dimension if dimension in MANY_VALUED_KINDS else ConstraintKind.UNTYPED,
        requested_value=stated,
        label=clipped_text(prompt or stated, _LABEL_LIMIT),
        source=ConstraintSource.USER_EXPLICIT,
        hard=True,
    )


def _read_in(
    domain: ThreadRequirements, dimension: ConstraintKind, note: str
) -> Constraint | None:
    added = {c.id for c in domain.turn_markers.requirements_added}
    read = [
        c
        for c in domain.requirements
        if c.id in added
        and c.quote
        and c.quote in note
        and dimension in (c.kind, ConstraintKind.UNTYPED)
    ]
    return read[0] if len(read) == 1 else None


def _stand_in(
    domain: ThreadRequirements,
    answer: UserQuestionAnswer,
    picked: Sequence[str],
    dimension: ConstraintKind,
) -> Constraint | None:
    reading = _picked_reading(answer.prompt, picked, dimension)
    if reading is None:
        return _read_in(domain, dimension, answer.note)
    [held] = domain.record_requirements([reading])
    return held


def apply_option_bindings(
    state: PipelineState,
    answers: list[UserQuestionAnswer],
    asked: Sequence[CardQuestion] = (),
    *,
    sheets: Mapping[str, Sequence[ParameterInfo]],
    replaced: Mapping[str, Sequence[str]] = _NO_STAND_INS,
) -> None:
    """Apply what each picked option binds, with no model in between.

    A value binds, an operator rewires its combine and a withdrawal retires.
    A picked reading a framing pass named is a requirement; else the one
    requirement the reader read in the note on the dimension ``asked`` names
    is the answer's. That requirement replaces each one ``replaced`` holds
    under the question's prompt. Every picked label is kept as a card pick,
    which states a cut an EDA export rests on, and a picked tail is held as a
    rule that each later study's own edge meets.
    """
    domain = state.domain
    entry = domain.operational_spec
    recorded = {q.question: q for q in domain.open_questions}
    dimensions = {q.prompt: q.dimension for q in asked}
    labels = {q.prompt: {o.label for o in q.options} for q in asked}
    choices = requirement_choices(domain.requirements)
    readings = domain.reading_labels()
    for answer in answers:
        question = recorded.get(answer.prompt)
        options = {o.label: o for o in question.options} if question else choices
        picked: list[str] = []
        domain.record_request_text(answer.note)
        for label in answer.chosen_labels:
            domain.pick_on_a_card(label)
            option = options.get(label)
            if option is not None:
                _apply(state, option, sheets)
            elif label in readings:
                domain.pick_reading(label)
                picked.append(label)
            elif label not in labels.get(answer.prompt, set()):
                domain.record_request_text(label)
        dimension = (
            question.dimension
            if question is not None
            else dimensions.get(answer.prompt, ConstraintKind.UNTYPED)
        )
        stand_in = _stand_in(domain, answer, picked, dimension)
        if stand_in is not None:
            gone = set(replaced.get(answer.prompt, ())) - {stand_in.id}
            domain.withdraw(
                (c for c in domain.requirements if c.id in gone), stand_in=stand_in
            )
    domain.operational_spec = domain.follow_readings(entry, domain.operational_spec)


def _without_picks(
    answers: Sequence[UserQuestionAnswer], labels: Collection[str]
) -> list[UserQuestionAnswer]:
    return [
        a.model_copy(
            update={"chosen_labels": [x for x in a.chosen_labels if x not in labels]}
        )
        for a in answers
    ]


def _with_refusals(
    answer: UserQuestionAnswer, refusals: Mapping[str, str]
) -> UserQuestionAnswer:
    refused = [refusals[x] for x in answer.chosen_labels if x in refusals]
    if not refused:
        return answer
    return CardAnswer.model_validate({**answer.model_dump(), "refused": refused})


def _asked(questions: Sequence[CardQuestion]) -> list[OpenQuestion]:
    """The card's questions as the thread holds an answered one."""
    return [
        AskedQuestion(
            question=q.prompt,
            dimension=q.dimension,
            options=[o.label for o in q.options],
        ).typed()
        for q in questions
        if q.prompt
    ]


async def consult_user(
    ctx: RunContext[LeadDeps],
    questions: list[CardQuestion],
    *,
    reply: CardReply,
) -> ToolReturn[list[UserQuestionAnswer]]:
    """Ask the user design questions that SHAPE the investigation, before a
    plan is built. Use this whenever a real fork exists - which searches to
    combine, a threshold that changes the steps, whether to add an arm -
    instead of guessing or bundling the choice into plan approval.

    A question FRAME or an edit recorded is asked exactly as the result's
    ``cardQuestions`` state it: its prompt and its option labels, each of
    which binds a value. A question of your own may offer options; a picked
    one that binds no recorded value comes back as the researcher's words,
    as an answer in the free-text note does. 'Drop <requirement>' and 'Keep
    <requirement>' bind a requirement the conversation holds; a card offers
    'Drop <requirement>' for a requirement the researcher stated and never
    recommends it or any other option of a question about that requirement
    but 'Keep <requirement>'. A reading a
    framing pass named, offered as written, states that reading. A question
    that asks for a stand-in names in ``replaces`` the numbers of the ledger's
    requirements the stand-in takes the place of.

    This pauses the turn: the user answers each question in a carousel
    (options + optional free-text note). A picked value is bound into the
    spec before you read the answers; the rest come back to you as hard
    constraints, so you can run (or re-run) ``frame_problem``, or
    ``edit_strategy`` over a strategy that holds a step. Ask only the few
    questions that genuinely change the answer; pick sensible defaults for
    everything else and state your assumptions in ``reply``, which streams
    above the card as the turn's reply. Do NOT ask "submit or request
    changes?" - the approval card already offers both. Background for a
    question goes in that question's ``context``.
    """
    del reply
    state = ctx.deps.state
    shown = the_card_asked(questions, state.domain.open_questions)
    pending = state.pending_approval
    card = "" if pending is None else pending.tool_call_id
    answers = answered_on_the_card(state.user_question_answers.get(card, []), shown)
    sheets, unread = await card_sheets(state, answers)
    unread_picks = picks_on_unread_sheets(state, answers, unread)
    no_values = picks_that_are_no_value(
        state, _without_picks(answers, unread_picks), sheets
    )
    left = mappings_the_plan_left(state, answers)
    picked = _without_picks(answers, {*unread_picks, *no_values, *left})
    refused = {
        **await picks_their_criteria_refuse(state, picked, sheets),
        **await refused_picks(state, picked),
    }
    refusals = {
        **{
            label: (
                f"{label!r} binds nothing: {why}. Frame the request again so the "
                "card offers values this parameter takes, or asks in free text"
            )
            for label, why in no_values.items()
        },
        **{
            label: (
                f"{label!r} binds nothing: {why}. Frame the request again so the "
                "card asks about the plan as it stands"
            )
            for label, why in left.items()
        },
        **{
            label: f"the site refused {label!r}, so it binds nothing: {why}"
            for label, why in refused.items()
        },
        **unread_picks,
    }
    asked = with_summary(
        [_with_refusals(a, refusals) for a in answers],
        f"{len(questions)} questions asked",
        ctx=ctx,
    )
    answered = "; ".join(
        [
            answers_text(
                answers, state.domain.open_questions, state.domain.operational_spec
            ),
            *refusals.values(),
        ]
    )
    answers = _without_picks(answers, {*unread_picks, *no_values, *left, *refused})
    if answers:
        # Their answers are new requirements, so one more frame is licensed.
        state.turn_markers.framed = False
        state.turn_markers.consulted = True
        apply_option_bindings(
            state,
            answers,
            shown,
            sheets=sheets,
            replaced=state.turn_markers.card_stand_ins.get(ctx.tool_call_id or "", {}),
        )
        state.domain.answer_open_questions(answered, on_card=True)
        state.domain.record_answered(_asked(shown))
    return asked
