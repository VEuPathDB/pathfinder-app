from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue, SinglePickValue
from veupathdb.domain.strategy import CombineOp

from strategist.domain.strategy.build_blocker import CardWaits, build_blocker
from strategist.domain.strategy.card_answers import spec_reshaped_by_card
from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    RequirementLink,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.organism_remedy import (
    OrthologyMapping,
    OrthologyReach,
    carried_by_orthology,
    mapped_by_orthology,
    orthology_transform,
)
from strategist.domain.strategy.organism_scope import NAMES_ONLY, SiteTaxa
from strategist.domain.strategy.orthology_questions import orthology_questions
from strategist.domain.strategy.question_options import MapByOrthology
from strategist.tests._support.orthology_mappings import (
    BRADYZOITE,
    GT1,
    LIVER,
    ME49,
    PBANKA,
    PF3D7,
    PVP01,
    experiment,
    intersected,
    kinases,
    leaf,
    organism_requirement,
    reach,
    signal_peptides,
)

_CARRIED = StructureNode(
    kind="combine",
    operator=CombineOp.INTERSECT,
    inputs=[
        leaf("c_kinase"),
        StructureNode(
            kind="transform", criterion_id="c_stage_orthologs", inputs=[leaf("c_stage")]
        ),
    ],
)


def _carried(spec: OperationalSpec, organism: str) -> OperationalSpec:
    return carried_by_orthology(spec, reach(), [organism_requirement(organism)])


def test_a_sibling_strain_carries_the_experiment_side_by_orthology() -> None:
    carried = _carried(intersected(kinases(GT1), experiment(BRADYZOITE, ME49)), GT1)

    assert carried.structure == SpecStructure(root=_CARRIED)
    transform = carried.criteria[-1]
    assert (transform.search_name, transform.role, transform.carried) == (
        "GenesByOrthologs",
        "transform",
        True,
    )
    assert transform.param_values == {
        "isSyntenic": SinglePickValue(value="no"),
        "organism": MultiPickValue(values=[GT1]),
    }
    assert transform.answers == [
        RequirementLink(requirement="r_organism", param="organism")
    ]
    assert orthology_questions(carried, reach()) == []


def test_carrying_twice_is_carrying_once() -> None:
    once = _carried(intersected(kinases(GT1), experiment(BRADYZOITE, ME49)), GT1)

    assert _carried(once, GT1) == once


def test_a_draft_that_no_longer_needs_the_transform_drops_it() -> None:
    carried = _carried(intersected(kinases(GT1), experiment(BRADYZOITE, ME49)), GT1)
    rebound = carried.model_copy(
        update={"criteria": [kinases(ME49), *carried.criteria[1:]]}
    )

    dropped = _carried(rebound, ME49)

    assert [c.id for c in dropped.criteria] == ["c_kinase", "c_stage"]
    assert (
        dropped.structure
        == intersected(kinases(ME49), experiment(BRADYZOITE, ME49)).structure
    )


def test_a_site_without_the_transform_carries_nothing() -> None:
    spec = intersected(kinases(GT1), experiment(BRADYZOITE, ME49))

    assert carried_by_orthology(spec, OrthologyReach(), []) == spec


def test_the_carried_step_says_its_evidence_comes_from_the_other_strain() -> None:
    carried = _carried(intersected(kinases(GT1), experiment(BRADYZOITE, ME49)), GT1)

    rationale = carried.criteria[-1].step_rationale

    assert rationale is not None
    assert rationale.facts_line() == (
        f"{GT1}: The {BRADYZOITE} search runs on an experiment of {ME49}, and no "
        f"parameter changes that organism, so its genes reach {GT1} through their "
        "orthologs."
    )


def test_another_species_asks_on_a_card_that_holds_the_build() -> None:
    spec = _carried(intersected(kinases(PF3D7), experiment(LIVER, PBANKA)), PF3D7)
    mapping = OrthologyMapping(
        mapped=["c_stage"], searches=[LIVER], source=[PBANKA], target=[PF3D7]
    )

    [question] = orthology_questions(spec, reach())

    assert (
        spec.structure
        == intersected(kinases(PF3D7), experiment(LIVER, PBANKA)).structure
    )
    assert question.question == (
        f"The {LIVER} search runs on an experiment of {PBANKA}, a species other "
        f"than {PF3D7}. Map its genes to their {PF3D7} orthologs?"
    )
    assert question.recommended_value == f"Map its genes to their {PF3D7} orthologs"
    assert [o.binding for o in question.options] == [
        MapByOrthology(mapping=mapping),
        MapByOrthology(mapping=mapping, leave_out=True),
    ]
    assert build_blocker(spec, [question], []) == CardWaits(questions=[question])


def test_two_organisms_of_two_parameters_ask_which_way_to_map() -> None:
    spec = intersected(signal_peptides("c_pf", PF3D7), signal_peptides("c_pv", PVP01))

    [question] = orthology_questions(_carried(spec, PF3D7), reach())

    assert question.question == (
        f"Gene ids of {PF3D7} and {PVP01} never match, so this INTERSECT finds "
        "no genes. Which genes should be mapped to the other organism's orthologs?"
    )
    assert [o.label for o in question.options] == [
        f"Map the {PF3D7} genes to {PVP01} orthologs",
        f"Map the {PVP01} genes to {PF3D7} orthologs",
    ]
    assert [o.binding for o in question.options] == [
        MapByOrthology(
            mapping=OrthologyMapping(mapped=["c_pf"], source=[PF3D7], target=[PVP01])
        ),
        MapByOrthology(
            mapping=OrthologyMapping(mapped=["c_pv"], source=[PVP01], target=[PF3D7])
        ),
    ]
    assert question.binds_into(spec) is True


def test_an_experiment_of_the_stated_organism_carries_nothing() -> None:
    spec = intersected(kinases(ME49), experiment(BRADYZOITE, ME49))

    assert _carried(spec, ME49) == spec
    assert orthology_questions(spec, reach()) == []


def test_a_site_without_the_transform_offers_no_mapping() -> None:
    spec = intersected(kinases(PF3D7), experiment(LIVER, PBANKA))

    assert orthology_questions(spec, OrthologyReach(taxa=NAMES_ONLY)) == []


def test_an_organism_no_read_tree_places_is_offered_no_mapping() -> None:
    spec = intersected(kinases(PF3D7), experiment(LIVER, PBANKA))
    unread = OrthologyReach(taxa=SiteTaxa(listed=frozenset()), sheet=reach().sheet)

    assert orthology_questions(spec, unread) == []


def test_an_uncarried_sibling_strain_is_asked_about_as_a_strain() -> None:
    spec = intersected(kinases(GT1), experiment(BRADYZOITE, ME49))

    [question] = orthology_questions(spec, reach())

    assert question.question == (
        f"The {BRADYZOITE} search runs on an experiment of {ME49}, a strain other "
        f"than {GT1}. Map its genes to their {GT1} orthologs?"
    )


def test_a_mapping_reaches_only_a_subtree_that_is_its_side() -> None:
    spec = intersected(kinases(PF3D7), experiment(LIVER, PBANKA))
    side = OrthologyMapping(mapped=["c_stage"], source=[PBANKA], target=[PF3D7])
    both = OrthologyMapping(
        mapped=["c_kinase", "c_stage", "c_gone"], source=[PBANKA], target=[PF3D7]
    )
    regrouped = spec.model_copy(
        update={"structure": SpecStructure(root=leaf("c_kinase"))}
    )

    assert (side.reaches(spec), both.reaches(spec), side.reaches(regrouped)) == (
        True,
        False,
        False,
    )


def test_a_card_mapping_whose_side_left_the_plan_reshapes_nothing() -> None:
    spec = intersected(kinases(PF3D7), experiment(LIVER, PBANKA))
    regrouped = spec.model_copy(
        update={"structure": SpecStructure(root=leaf("c_kinase"))}
    )
    [question] = orthology_questions(spec, reach())

    reshaped = spec_reshaped_by_card(
        regrouped, question.options[0], {"c_stage_orthologs": reach().sheet}, []
    )

    assert reshaped == regrouped


def test_a_mapping_that_reaches_no_subtree_leaves_the_spec_unchanged() -> None:
    spec = intersected(kinases(PF3D7), experiment(LIVER, PBANKA))
    regrouped = spec.model_copy(
        update={"structure": SpecStructure(root=leaf("c_kinase"))}
    )
    side = OrthologyMapping(mapped=["c_stage"], source=[PBANKA], target=[PF3D7])
    transform = orthology_transform(
        side,
        reach().sheet,
        record_class="transcript",
        requirements=[],
        chosen_by="chosen",
        basis=side.reason(),
    )

    assert mapped_by_orthology(regrouped, side, transform) == regrouped
