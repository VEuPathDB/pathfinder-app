from __future__ import annotations

from strategist.domain.strategy.constraints import ConstraintKind
from strategist.domain.strategy.operational_spec import OperationalSpec
from strategist.domain.strategy.organism_remedy import (
    OrthologyMapping,
    OrthologyReach,
    orthology_offers,
    scope_text,
)
from strategist.domain.strategy.question_options import (
    MapByOrthology,
    TypedOption,
    option_id,
)
from strategist.domain.strategy.questions import OpenQuestion


def _option(label: str, binding: MapByOrthology) -> TypedOption:
    return TypedOption(id=option_id(label), label=label, binding=binding)


def _named(organisms: list[str]) -> str:
    return scope_text(set(organisms))


def _experiment_question(mapping: OrthologyMapping) -> OpenQuestion:
    source, target = _named(mapping.source), _named(mapping.target)
    searches = ", ".join(mapping.searches)
    carry = f"Map its genes to their {target} orthologs"
    rank = "a strain" if mapping.same_species else "a species"
    return OpenQuestion(
        question=(
            f"The {searches} search runs on an experiment of {source}, {rank} "
            f"other than {target}. Map its genes to their {target} orthologs?"
        ),
        dimension=ConstraintKind.ORTHOLOG,
        recommended_value=carry,
        options=[
            _option(carry, MapByOrthology(mapping=mapping)),
            _option(
                f"Leave out the {searches} search",
                MapByOrthology(mapping=mapping, leave_out=True),
            ),
        ],
    )


def _direction_question(mappings: list[OrthologyMapping]) -> OpenQuestion:
    first, second = (_named(m.source) for m in mappings)
    return OpenQuestion(
        question=(
            f"Gene ids of {first} and {second} never match, so this INTERSECT "
            "finds no genes. Which genes should be mapped to the other organism's "
            "orthologs?"
        ),
        dimension=ConstraintKind.ORTHOLOG,
        options=[
            _option(
                f"Map the {_named(m.source)} genes to {_named(m.target)} orthologs",
                MapByOrthology(mapping=m),
            )
            for m in mappings
        ],
    )


def orthology_questions(
    spec: OperationalSpec | None, reach: OrthologyReach
) -> list[OpenQuestion]:
    if spec is None or not reach.serves_the_transform:
        return []
    return [
        _experiment_question(offer[0])
        if len(offer) == 1
        else _direction_question(offer)
        for offer in orthology_offers(spec, reach.taxa)
    ]


__all__ = ["orthology_questions"]
