"""A question the researcher answered is a question, never a requirement: it
yields no retired row. A card answer on a dimension replaces the
requirement an earlier answer stated there, and the retired row names both in
the researcher's words."""

from __future__ import annotations

from uuid import uuid4

import pytest
from assistant_core.graph.turn_state import (
    ConsultOption,
    PendingApproval,
    UserQuestionAnswer,
)
from veupathdb.domain.parameters import SinglePickValue
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead import card_sheets
from strategist.ai.lead.card_question import CardQuestion
from strategist.ai.lead.lead_consult import consult_user
from strategist.ai.lead.recorded_cards import card_questions
from strategist.ai.lead.sub_agent_tools import LeadDeps
from strategist.ai.lead.turn_facts import turn_facts
from strategist.domain.requirement_checks import grounded_check
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    DataTypeValue,
    GroundedConstraint,
    ReplacedLifecycle,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    Measurement,
    OperationalSpec,
)
from strategist.domain.strategy.questions import (
    OpenQuestion,
    SlotQuestion,
    with_withdrawals,
)
from strategist.tests._support.run_context import run_context_for
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    read_by_the_reader,
    requirement,
)

_COMPARISONS = "samples_fc_direct_generic_page"
_AMA_TERM = "amastigoteVsPromastigote (microarray)"
_PNA_TERM = "pnaVsPromastigote (microarray)"


def _study() -> Criterion:
    return Criterion(
        id="step_bb9551dc",
        text="up-regulated in amastigotes compared with promastigotes",
        search_name="GenesByMicroarrayDirectWithConfidencelmajFriedlin",
        resolved_params={
            _COMPARISONS: BoundValue(
                value=SinglePickValue(value=_PNA_TERM), source="default"
            )
        },
        param_display_names={_COMPARISONS: "Comparisons"},
        measurements=[
            Measurement(
                kind="vocabulary_label",
                param=_COMPARISONS,
                label="PNA - Metacyclic Promastigote vs. Early Log Procyclic "
                "Promastigote (microarray)",
                reading=_PNA_TERM,
            )
        ],
    )


def _comparison_question() -> OpenQuestion:
    return SlotQuestion(
        question="Which comparison should the expression step use?",
        dimension=ConstraintKind.COMPARATOR,
        criterion_id="step_bb9551dc",
        param_name=_COMPARISONS,
        options=[_PNA_TERM, _AMA_TERM],
    ).typed(_study(), noun="gene")


def _deps(*questions: OpenQuestion) -> LeadDeps:
    return lead_deps(
        pipeline_state(
            "tritrypdb",
            user_prompt="an answer to the card",
            user_message_id=uuid4(),
            domain=StrategyDomainState(
                operational_spec=OperationalSpec(criteria=[_study()]),
                open_questions=list(questions),
            ),
        )
    )


async def _answer(
    deps: LeadDeps, card: CardQuestion, label: str, call_id: str = "call_card"
) -> None:
    await _answered(
        deps,
        card,
        UserQuestionAnswer(
            question_id=card.id, prompt=card.prompt, chosen_labels=[label]
        ),
        call_id,
    )


async def _answered(
    deps: LeadDeps, card: CardQuestion, answer: UserQuestionAnswer, call_id: str
) -> None:
    deps.state.pending_approval = PendingApproval(
        phase="lead", tool_call_id=call_id, tool_name="consult_user"
    )
    deps.state.user_question_answers = {call_id: [answer]}
    await consult_user(
        run_context_for(deps, call_id), questions=[card], reply="One question."
    )


async def test_a_typed_card_answer_leaves_no_retired_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The tritrypdb card answered with a value: the step holds it, and the
    facts show no retired row naming the card prompt."""

    async def _unread(**_kwargs: object) -> dict[str, list[ParameterInfo]]:
        return {}

    monkeypatch.setattr(card_sheets, "parameters_of_searches", _unread)
    question = _comparison_question()
    deps = _deps(question)
    [card] = card_questions([question])
    ama = next(o.label for o in card.options if "amastigote" in o.label)

    await _answer(deps, card, ama)

    domain = deps.state.domain
    assert domain.retired_requirements == []
    assert [q.question for q in domain.answered_questions] == [question.question]
    assert turn_facts(deps).retired == []
    spec = domain.operational_spec
    assert spec is not None
    assert spec.criteria[0].resolved_params[_COMPARISONS].value == SinglePickValue(
        value=_AMA_TERM
    )


def _leads_card(prompt: str, *labels: str) -> CardQuestion:
    return CardQuestion(
        id="expression_study",
        prompt=prompt,
        dimension=ConstraintKind.DATA_TYPE,
        options=[ConsultOption(label=label) for label in labels],
    )


_LOOK = "Look for a Leishmania major microarray study"
_USE = "Use the available Leishmania major RNA-Seq study"


def _data(words: str, quote: str) -> Constraint:
    return Constraint(
        kind=ConstraintKind.DATA_TYPE,
        requested_value=words,
        label=words,
        source=ConstraintSource.USER_EXPLICIT,
        quote=quote,
        value=DataTypeValue(data="rna_seq" if words == "RNA-Seq" else "microarray"),
    )


async def _noted(
    deps: LeadDeps, prompt: str, note: str, read: Constraint, call_id: str
) -> None:
    read_by_the_reader(deps.state, note, read)
    card = _leads_card(prompt)
    answer = UserQuestionAnswer(question_id=card.id, prompt=prompt, note=note)
    await _answered(deps, card, answer, call_id)


async def test_a_read_data_type_replaces_the_one_an_earlier_answer_named() -> None:
    deps = _deps()
    await _noted(
        deps,
        "Keep the study or look for another?",
        _LOOK,
        _data("microarray", _LOOK),
        "call_card",
    )
    await _noted(
        deps,
        "Use this study or another species?",
        _USE,
        _data("RNA-Seq", _USE),
        "call_card_2",
    )

    domain = deps.state.domain
    [held] = domain.requirements
    [retired] = domain.retired_requirements
    assert (held.requested_value, held.value, held.quote) == (
        "RNA-Seq",
        DataTypeValue(data="rna_seq"),
        _USE,
    )
    assert (
        retired.constraint.requested_value,
        retired.constraint.quote,
        retired.lifecycle,
    ) == ("microarray", _LOOK, ReplacedLifecycle(by=held.id))


def test_answering_questions_retires_no_requirement() -> None:
    domain = StrategyDomainState(
        open_questions=[_comparison_question()],
        requirements=[requirement(ConstraintKind.UNTYPED, "localisation", "secreted")],
    )

    domain.answer_open_questions("Comparisons amastigote", on_card=True)

    assert domain.retired_requirements == []
    assert [c.requested_value for c in domain.requirements] == ["secreted"]
    assert [q.question for q in domain.answered_questions] == [
        "Which comparison should the expression step use?"
    ]


async def test_a_kept_requirement_stays_open_and_stays_a_gap() -> None:
    """Keep on the drop-or-keep card retires nothing, states nothing new, and
    the requirement no search states is still a gap."""
    fold = requirement(ConstraintKind.FOLD_CHANGE, "fold-change cutoff", "1.5-fold")
    [question] = with_withdrawals([], [fold], criteria=[])
    deps = _deps(question)
    deps.state.domain.requirements = [fold]
    [card] = card_questions([question])

    await _answer(deps, card, "Keep 1.5-fold")

    domain = deps.state.domain
    assert domain.requirements == [fold]
    assert domain.retired_requirements == []
    assert turn_facts(deps).retired == []
    check = grounded_check(
        GroundedConstraint(constraint=fold, status=ConstraintStatus.UNGROUNDABLE)
    )
    assert (check.status, check.requirement) == ("fail", fold.id)
