"""A card answer states the requirement the reader read in its words, and that
requirement replaces each one the card names; code reads no value in the words."""

from __future__ import annotations

import pytest
from assistant_core.graph.turn_state import UserQuestionAnswer

from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.card_question import CardQuestion
from strategist.ai.lead.derive import unmet_requirements
from strategist.ai.lead.lead_consult import apply_option_bindings
from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    FoldChangeValue,
    PercentileValue,
    ReplacedLifecycle,
    RequirementValue,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.requirement_coverage import requirements_no_step_meets
from strategist.tests.unit.ai.lead.conftest import pipeline_state, read_by_the_reader

_PROMPT = "The study's export keeps genes at 4-fold. Which cut should hold?"


def _stated(
    kind: ConstraintKind, words: str, value: RequirementValue, key: str
) -> Constraint:
    return Constraint(
        id=key,
        kind=kind,
        requested_value=words,
        label=words,
        source=ConstraintSource.USER_EXPLICIT,
        quote=words,
        value=value,
    )


_FIVE_FOLD = _stated(
    ConstraintKind.FOLD_CHANGE,
    "at least 5-fold",
    FoldChangeValue(cut=5, direction="up"),
    "r_fold",
)
_FOUR_FOLD = _stated(
    ConstraintKind.FOLD_CHANGE,
    "4-fold",
    FoldChangeValue(cut=4, direction="up"),
    "r_four",
)
_TOP_TEN = _stated(
    ConstraintKind.PERCENTILE,
    "top 10%",
    PercentileValue(end="top", share=10),
    "r_top",
)


def _exported_at_four_fold() -> OperationalSpec:
    return OperationalSpec(
        goal="genes up in hyphae",
        criteria=[
            Criterion(
                id="step_deseq",
                text="upregulated in hyphae compared with yeast form",
                answers=[RequirementLink(requirement=_FIVE_FOLD.id)],
                analysis=AnalysisBinding.model_validate(
                    {
                        "datasetId": "DS_fungidb_hyphae",
                        "method": "DESeq",
                        "effectDirection": "upOnly",
                        "effectSizeThreshold": 2,
                        "effectSizeLabel": "log2(Fold Change)",
                        "significanceThreshold": 0.05,
                        "words": "serum 37C over 30C YEPD",
                    }
                ),
            )
        ],
    )


def _answered(note: str, *read: Constraint) -> PipelineState:
    state = pipeline_state(
        domain=StrategyDomainState(
            requirements=[_FIVE_FOLD], operational_spec=_exported_at_four_fold()
        )
    )
    read_by_the_reader(state, note, *read)
    card = CardQuestion(
        id="q1", prompt=_PROMPT, dimension=ConstraintKind.FOLD_CHANGE, replaces=["R1"]
    )
    answer = UserQuestionAnswer(question_id="q1", prompt=_PROMPT, note=note)
    apply_option_bindings(
        state, [answer], [card], sheets={}, replaced={_PROMPT: [_FIVE_FOLD.id]}
    )
    return state


def _refused(state: PipelineState) -> tuple[str, ...]:
    spec = _exported_at_four_fold()
    unmet = unmet_requirements(state, None, spec)
    found = requirements_no_step_meets(unmet, state.domain.requirements).found
    return tuple(p.sentence for p in found)


def test_a_read_fold_replaces_the_stated_fold_and_unblocks_the_build() -> None:
    state = _answered("4-fold is fine", _FOUR_FOLD)

    [held] = state.domain.requirements
    [retired] = state.domain.retired_requirements
    assert (held.requested_value, held.value) == (
        "4-fold",
        FoldChangeValue(cut=4, direction="up"),
    )
    assert (retired.constraint.id, retired.lifecycle) == (
        _FIVE_FOLD.id,
        ReplacedLifecycle(by=held.id),
    )
    assert _refused(state) == ()


@pytest.mark.parametrize(
    "note", ["4-fold is fine", "2-fold down", "whatever the study used"]
)
def test_words_the_reader_read_nothing_in_keep_the_stated_fold(note: str) -> None:
    state = _answered(note)

    assert (state.domain.requirements, len(_refused(state))) == ([_FIVE_FOLD], 1)


def test_a_read_value_of_another_dimension_replaces_nothing() -> None:
    state = _answered("top 10% is fine", _TOP_TEN)

    assert [c.requested_value for c in state.domain.requirements] == [
        "at least 5-fold",
        "top 10%",
    ]
    assert state.domain.retired_requirements == []


@pytest.mark.parametrize(
    "dimension",
    [
        ConstraintKind.PERCENTILE,
        ConstraintKind.STATISTICAL_THRESHOLD,
        ConstraintKind.DATA_TYPE,
        ConstraintKind.ORGANISM,
        ConstraintKind.RECORD_TYPE,
        ConstraintKind.PROPERTY,
        ConstraintKind.UNTYPED,
    ],
)
def test_a_note_the_reader_read_nothing_in_states_no_requirement(
    dimension: ConstraintKind,
) -> None:
    prompt = "Which value should replace this?"
    state = pipeline_state(domain=StrategyDomainState())
    card = CardQuestion(id="q1", prompt=prompt, dimension=dimension)
    answer = UserQuestionAnswer(
        question_id="q1", prompt=prompt, note="p-value below 1e-5, a GPI anchor"
    )

    apply_option_bindings(state, [answer], [card], sheets={})

    assert state.domain.requirements == []
