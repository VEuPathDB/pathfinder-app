"""Words typed on a card state a value of one dimension when that dimension's
reader reads exactly one value in them."""

from __future__ import annotations

import pytest
from assistant_core.graph.turn_state import UserQuestionAnswer

from strategist.ai.graph.state import PipelineState, StrategyDomainState
from strategist.ai.lead.answer_requirements import SiteWords, answer_requirement
from strategist.ai.lead.card_question import CardQuestion
from strategist.ai.lead.derive import unmet_requirements
from strategist.ai.lead.lead_consult import apply_option_bindings
from strategist.domain.strategy.analysis_binding import AnalysisBinding
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    DataTypeValue,
    FoldChangeValue,
    PercentileValue,
    RecordTypeValue,
    ReplacedLifecycle,
    RequirementValue,
    SignificanceValue,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.requirement_coverage import requirements_no_step_meets
from strategist.tests._support.orthomcl_record_classes import GROUP, SEQUENCE
from strategist.tests.unit.ai.lead.conftest import pipeline_state

_PROMPT = "The study's export keeps genes at 4-fold. Which cut should hold?"
_FIVE_FOLD = Constraint(
    id="r_fold",
    kind=ConstraintKind.FOLD_CHANGE,
    requested_value="at least 5-fold",
    label="at least 5-fold",
    source=ConstraintSource.USER_EXPLICIT,
    quote="at least 5-fold",
    value=FoldChangeValue(cut=5, direction="up"),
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


def _answered(note: str) -> PipelineState:
    state = pipeline_state(
        domain=StrategyDomainState(
            requirements=[_FIVE_FOLD], operational_spec=_exported_at_four_fold()
        )
    )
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


def test_a_typed_fold_replaces_the_stated_fold_and_unblocks_the_build() -> None:
    state = _answered("4-fold is fine")

    [held] = state.domain.requirements
    [retired] = state.domain.retired_requirements
    assert (held.requested_value, held.value) == (
        "4-fold",
        FoldChangeValue(cut=4, scale="fold", direction="up"),
    )
    assert (retired.constraint.id, retired.lifecycle) == (
        _FIVE_FOLD.id,
        ReplacedLifecycle(by=held.id),
    )
    assert _refused(state) == ()


@pytest.mark.parametrize(
    ("note", "held", "value"),
    [
        ("2-fold down", [_FIVE_FOLD], FoldChangeValue(cut=2, direction="down")),
        ("3-fold upregulated", [], FoldChangeValue(cut=3, direction="up")),
        ("3-fold lower", [], FoldChangeValue(cut=3, direction="down")),
        ("up to 3-fold", [], FoldChangeValue(cut=3, direction="either")),
    ],
)
def test_a_typed_fold_takes_the_direction_its_words_state(
    note: str, held: list[Constraint], value: FoldChangeValue
) -> None:
    answered = answer_requirement(
        _PROMPT, [], note, ConstraintKind.FOLD_CHANGE, _ORTHOMCL, held
    )

    assert (None if answered is None else answered.value) == value


def test_a_typed_fold_naming_both_directions_states_none() -> None:
    answered = answer_requirement(
        _PROMPT, [], "2-fold up or down", ConstraintKind.FOLD_CHANGE, _ORTHOMCL
    )

    assert [answered] == [None]


def test_words_that_state_no_fold_keep_the_stated_fold() -> None:
    state = _answered("whatever the study used")

    assert (state.domain.requirements, len(_refused(state))) == ([_FIVE_FOLD], 1)


_ORTHOMCL = SiteWords(
    record_classes={
        SEQUENCE.url_segment: SEQUENCE.display_name_plural or "",
        GROUP.url_segment: GROUP.display_name_plural or "",
    }
)


def _stated(kind: ConstraintKind, words: str, value: RequirementValue) -> Constraint:
    return Constraint(
        id=f"r_{kind.value}",
        kind=kind,
        requested_value=words,
        label=words,
        source=ConstraintSource.USER_EXPLICIT,
        quote=words,
        value=value,
    )


_STAND_INS = [
    pytest.param(
        _stated(
            ConstraintKind.DATA_TYPE, "microarray", DataTypeValue(data="microarray")
        ),
        "RNA-seq is fine",
        "RNA-seq",
        DataTypeValue(data="rna_seq"),
        id="data_type",
    ),
    pytest.param(
        _stated(
            ConstraintKind.PERCENTILE,
            "top 5%",
            PercentileValue(end="top", share=5),
        ),
        "10% is fine",
        "10%",
        PercentileValue(end="top", share=10),
        id="percentile_share",
    ),
    pytest.param(
        _stated(
            ConstraintKind.PERCENTILE,
            "top 5%",
            PercentileValue(end="top", share=5),
        ),
        "keep genes above the 90th percentile",
        "90th percentile",
        PercentileValue(end="top", share=10),
        id="percentile_rank",
    ),
    pytest.param(
        _stated(
            ConstraintKind.STATISTICAL_THRESHOLD,
            "FDR below 0.01",
            SignificanceValue(statistic="fdr", at_most=0.01),
        ),
        "0.05 is fine",
        "0.05",
        SignificanceValue(statistic="fdr", at_most=0.05),
        id="significance",
    ),
    pytest.param(
        _stated(
            ConstraintKind.RECORD_TYPE,
            "proteins",
            RecordTypeValue(record_class=SEQUENCE.url_segment),
        ),
        "ortholog groups are fine",
        "ortholog groups",
        RecordTypeValue(record_class=GROUP.url_segment),
        id="record_type",
    ),
]


@pytest.mark.parametrize(("asked", "note", "words", "value"), _STAND_INS)
def test_typed_words_replace_the_requirement_the_card_names(
    asked: Constraint, note: str, words: str, value: RequirementValue
) -> None:
    prompt = f"Which {asked.kind.value} should hold?"
    state = pipeline_state(domain=StrategyDomainState(requirements=[asked]))
    card = CardQuestion(id="q1", prompt=prompt, dimension=asked.kind, replaces=["R1"])
    answer = UserQuestionAnswer(question_id="q1", prompt=prompt, note=note)

    apply_option_bindings(
        state,
        [answer],
        [card],
        sheets={},
        replaced={prompt: [asked.id]},
        site=_ORTHOMCL,
    )

    [held] = state.domain.requirements
    [retired] = state.domain.retired_requirements
    assert (held.requested_value, held.value) == (words, value)
    assert (retired.constraint.id, retired.lifecycle) == (
        asked.id,
        ReplacedLifecycle(by=held.id),
    )


@pytest.mark.parametrize(
    ("dimension", "note"),
    [
        (ConstraintKind.FOLD_CHANGE, "2-fold or 4-fold"),
        (ConstraintKind.PERCENTILE, "top 10% or bottom 5%"),
        (ConstraintKind.STATISTICAL_THRESHOLD, "0.01 with 2 replicates"),
        (ConstraintKind.RECORD_TYPE, "proteins and ortholog groups"),
        (ConstraintKind.DATA_TYPE, "RNA-seq or microarray"),
    ],
)
def test_words_that_write_two_values_state_none(
    dimension: ConstraintKind, note: str
) -> None:
    assert [answer_requirement(_PROMPT, [], note, dimension, _ORTHOMCL)] == [None]
