"""The orthology round trip keeps the source organism only under an INTERSECT
with the source, over a copy of the source, with one synteny value on both legs."""

from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue, SinglePickValue
from veupathdb.domain.strategy import (
    CombineOp,
    StrategyStepNode,
)

from strategist.domain.strategy.operational_spec import (
    Criterion,
    StructureNode,
)
from strategist.domain.strategy.orthology import (
    OrganismChange,
    organism_change,
    round_trip_refusal,
)
from strategist.tests._support.bound_values import bound

from ._orthology import (
    ORGANISM_PARAMS,
    ORTHOLOGS,
    SOURCE,
    TARGET,
    copy_of,
    round_trip_spec,
    seed_criteria,
    seed_node,
    trip,
)


def _kinds(node: StructureNode) -> list[str]:
    return [node.kind, *(kind for child in node.inputs for kind in _kinds(child))]


_KEEP_THE_SOURCE = (
    "c_back (Transform by Orthology) maps the genes of c_to back to Plasmodium "
    "falciparum 3D7. A round trip alone returns every source gene that is an "
    "ortholog or a paralog of a mapped gene, which holds genes the source never "
    'held. Keep the source genes: state {"kind": "combine", "operator": '
    '"INTERSECT", "inputs": [<the source subtree>, <the transform back>]}, and '
    'give the first transform {"kind": "copy", "inputs": [<the source '
    "subtree>]} as its input."
)


def test_a_round_trip_without_the_intersect_is_refused() -> None:
    spec = round_trip_spec(trip(seed_node()))

    assert round_trip_refusal(spec) == _KEEP_THE_SOURCE


def test_a_round_trip_over_a_subtree_the_intersect_does_not_hold_is_refused() -> None:
    root = StructureNode(
        kind="combine",
        operator=CombineOp.INTERSECT,
        inputs=[
            seed_node(),
            trip(copy_of(StructureNode(kind="leaf", criterion_id="c_signal"))),
        ],
    )

    assert round_trip_refusal(round_trip_spec(root)) == _KEEP_THE_SOURCE


def test_legs_with_different_synteny_values_are_refused() -> None:
    assert round_trip_refusal(round_trip_spec(back_syntenic="no")) == (
        "c_to and c_back are the two legs of one round trip, and isSyntenic "
        "differs: yes and no. Both legs carry the same values, except the "
        "organism each maps to."
    )


def test_only_a_round_trip_the_edit_touches_is_read() -> None:
    spec = round_trip_spec(trip(seed_node()))

    assert (
        round_trip_refusal(spec, touched={"c_signal"}),
        round_trip_refusal(spec, touched={"c_to"}),
    ) == (None, _KEEP_THE_SOURCE)


def _carried(organism: str) -> StrategyStepNode:
    seed = StrategyStepNode(
        search_name="GenesWithSignalPeptide",
        parameters={"organism": MultiPickValue(values=[SOURCE])},
    )
    return StrategyStepNode(
        search_name=ORTHOLOGS,
        parameters={
            "organism": MultiPickValue(values=[organism]),
            "isSyntenic": SinglePickValue(value="no"),
        },
        primary_input=seed,
    )


def test_a_carry_changes_the_organism_of_the_records() -> None:
    assert organism_change(_carried(TARGET), ORGANISM_PARAMS) == OrganismChange(
        seed=[SOURCE], records=[TARGET]
    )


def test_a_search_the_map_does_not_name_changes_no_organism() -> None:
    marked = {"GenesWithSignalPeptide": "organism"}

    assert (
        organism_change(_carried(TARGET), marked),
        organism_change(_carried(TARGET), {**marked, ORTHOLOGS: "organism"}),
    ) == (None, OrganismChange(seed=[SOURCE], records=[TARGET]))


def test_a_round_trip_reads_the_organism_each_criterion_marks() -> None:
    unmarked = [c.model_copy(update={"organism_param": None}) for c in seed_criteria()]

    assert round_trip_refusal(round_trip_spec(trip(seed_node()), seed=unmarked)) is None
    assert round_trip_refusal(round_trip_spec(trip(seed_node()))) == _KEEP_THE_SOURCE


def test_the_change_reads_as_the_records_and_the_seed() -> None:
    change = OrganismChange(seed=[SOURCE], records=[TARGET])

    assert change.line() == f"{TARGET} (the seed searched {SOURCE})"


_COPY_BESIDE_ITS_SOURCE = (
    "A copy sits beside the subtree it restates under one combine, so the "
    "combine joins the same genes twice. A copy is the input of the first "
    'transform of a round trip: state {"kind": "combine", "operator": '
    '"INTERSECT", "inputs": [<the source subtree>, <the transform back>]}, and '
    'give the first transform {"kind": "copy", "inputs": [<the source '
    "subtree>]} as its input."
)


def test_a_copy_beside_its_own_leaf_is_refused() -> None:
    signal = StructureNode(kind="leaf", criterion_id="c_signal")
    root = StructureNode(
        kind="combine", operator=CombineOp.INTERSECT, inputs=[signal, copy_of(signal)]
    )

    assert round_trip_refusal(round_trip_spec(root)) == _COPY_BESIDE_ITS_SOURCE


def test_a_copy_beside_its_own_subtree_is_refused() -> None:
    root = StructureNode(
        kind="combine",
        operator=CombineOp.UNION,
        inputs=[copy_of(seed_node()), seed_node()],
    )

    assert round_trip_refusal(round_trip_spec(root)) == _COPY_BESIDE_ITS_SOURCE


def _with_terms(criterion: Criterion, terms: list[str]) -> Criterion:
    values = {name: held.value for name, held in criterion.resolved_params.items()}
    return criterion.model_copy(
        update={
            "resolved_params": bound(
                {**values, "domains": MultiPickValue(values=terms)}
            )
        }
    )


def test_legs_that_state_the_same_picks_in_another_order_pass() -> None:
    spec = round_trip_spec()
    legs = {"c_to": ["TM", "SP"], "c_back": ["SP", "TM"]}

    reordered = spec.model_copy(
        update={
            "criteria": [
                _with_terms(c, legs[c.id]) if c.id in legs else c for c in spec.criteria
            ]
        }
    )

    assert (round_trip_refusal(spec), round_trip_refusal(reordered)) == (None, None)
