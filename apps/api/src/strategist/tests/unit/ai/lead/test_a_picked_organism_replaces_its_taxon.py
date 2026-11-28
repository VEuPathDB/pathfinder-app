from __future__ import annotations

from uuid import uuid4

from assistant_core.graph.turn_state import UserQuestionAnswer
from veupathdb.domain.parameters import MultiPickValue, ParamValue, StringValue

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.lead_consult import apply_option_bindings
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
)
from strategist.domain.strategy.organism_picks import (
    OrganismPick,
    organism_questions,
)
from strategist.tests.unit.ai.lead.conftest import pipeline_state

_TAXON = "Plasmodium falciparum"
_QUOTE = "plasmodium falciparum"
_STRAIN = "Plasmodium falciparum 3D7"
_SIBLING = "Plasmodium falciparum IT"
_OTHER = "Plasmodium vivax P01"


def _criterion(criterion_id: str, value: ParamValue) -> Criterion:
    return Criterion(
        id=criterion_id,
        text=criterion_id,
        search_name="GenesByTaxon",
        organism_param="organism",
        resolved_params={"organism": BoundValue(value=value, source="stated")},
    )


def _organisms_after_the_pick(*criteria: Criterion) -> dict[str, ParamValue]:
    requirement = Constraint(
        kind=ConstraintKind.ORGANISM,
        requested_value=_TAXON,
        label="organism",
        source=ConstraintSource.USER_EXPLICIT,
        quote=_QUOTE,
    )
    pick = OrganismPick.of(_QUOTE, [_STRAIN, _SIBLING])
    [question] = organism_questions([requirement], [pick], [])
    state = pipeline_state(
        user_message_id=uuid4(),
        domain=StrategyDomainState(
            open_questions=[question],
            organism_picks=[pick],
            operational_spec=OperationalSpec(goal="g", criteria=list(criteria)),
        ),
    )
    state.domain.requirements = [requirement]

    apply_option_bindings(
        state,
        [
            UserQuestionAnswer(
                question_id="q1", prompt=question.question, chosen_labels=[_STRAIN]
            )
        ],
        sheets={},
    )

    spec = state.domain.operational_spec
    assert spec is not None
    return {c.id: c.param_values["organism"] for c in spec.criteria}


def test_an_entry_under_the_taxon_is_replaced_by_the_pick() -> None:
    assert _organisms_after_the_pick(
        _criterion("c_sibling", MultiPickValue(values=[_SIBLING, _OTHER])),
        _criterion("c_one", StringValue(value=_SIBLING)),
    ) == {
        "c_sibling": MultiPickValue(values=[_STRAIN, _OTHER]),
        "c_one": StringValue(value=_STRAIN),
    }


def test_a_value_spelled_like_the_quote_is_not_the_taxon() -> None:
    assert _organisms_after_the_pick(
        _criterion("c_quote", MultiPickValue(values=[_QUOTE, _OTHER])),
    ) == {"c_quote": MultiPickValue(values=[_QUOTE, _OTHER])}
