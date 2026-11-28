from __future__ import annotations

import pytest
from veupathdb.domain.parameters import (
    MultiPickValue,
    PhyleticTree,
    SinglePickValue,
    StringValue,
)
from veupathdb.testing.wdk_fixtures import load_recorded
from veupathdb.wdk import WDKSearchResponse, phyletic_tree_of

from strategist.ai.graph.state import StrategyDomainState
from strategist.ai.lead.derive import unmet_requirements
from strategist.ai.lead.limit_messages import unmet_requirement_message
from strategist.ai.lead.sub_agent_dispatch import build_the_spec
from strategist.domain.strategy.constraint_grounding import ground_against_spec
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    GroundedConstraint,
    OrganismValue,
    OrthologValue,
    PropertyValue,
)
from strategist.domain.strategy.data_marks import DataMarks
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    CriterionRole,
    OperationalSpec,
    RequirementLink,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.requirement_coverage import requirements_no_step_meets
from strategist.platform.refusals import ProblemsRefusal
from strategist.tests.unit.ai.lead.conftest import lead_deps, pipeline_state

_ORGANISM = Constraint(
    id="d15923587319",
    kind=ConstraintKind.ORGANISM,
    requested_value="Plasmodium falciparum 3D7",
    label="Plasmodium falciparum 3D7",
    source=ConstraintSource.USER_EXPLICIT,
    quote="Plasmodium falciparum 3D7",
    value=OrganismValue(organism="Plasmodium falciparum 3D7"),
)
_SIGNAL = Constraint(
    id="9012efac96f1",
    kind=ConstraintKind.PROPERTY,
    requested_value="predicted signal peptide",
    label="predicted signal peptide",
    source=ConstraintSource.USER_EXPLICIT,
    quote="predicted signal peptide",
    value=PropertyValue(phrase="predicted signal peptide"),
)
_SYNTENIC = Constraint(
    id="b637e4b8916a",
    kind=ConstraintKind.ORTHOLOG,
    requested_value="syntenic orthologs in Toxoplasma gondii ME49",
    label="syntenic orthologs in Toxoplasma gondii ME49",
    source=ConstraintSource.USER_EXPLICIT,
    quote="syntenic orthologs in Toxoplasma gondii ME49",
    value=OrthologValue(organisms=["Toxoplasma gondii ME49"], syntenic=True),
)
_HELD = [_ORGANISM, _SIGNAL, _SYNTENIC]
_UNMET = (
    "The requirement 'syntenic orthologs in Toxoplasma gondii ME49' is not met by "
    "any step: asked syntenic orthologs, isSyntenic holds 'no'."
)


def _bound(value: MultiPickValue | SinglePickValue | StringValue) -> BoundValue:
    return BoundValue(value=value, source="stated")


def _recorded_x5() -> OperationalSpec:
    """The recorded uat-x5 answer turn: the transform answers no requirement and
    binds isSyntenic to no."""
    return OperationalSpec(
        criteria=[
            Criterion(
                id="c_signal_peptide",
                text="Predicted signal peptide in Plasmodium falciparum 3D7 genes",
                search_name="GenesWithSignalPeptide",
                record_class="transcript",
                organism_param="organism",
                answers=[
                    RequirementLink(requirement=_ORGANISM.id, param="organism"),
                    RequirementLink(requirement=_SIGNAL.id),
                ],
                resolved_params={
                    "organism": _bound(
                        MultiPickValue(values=["Plasmodium falciparum 3D7"])
                    )
                },
            ),
            Criterion(
                id="c_syntenic_orthologs_tgme49",
                text="Carry the intersection to all orthologs in Toxoplasma gondii ME49",
                search_name="GenesByOrthologs",
                record_class="transcript",
                role="transform",
                organism_param="organism",
                resolved_params={
                    "organism": _bound(
                        MultiPickValue(values=["Toxoplasma gondii ME49"])
                    ),
                    "isSyntenic": _bound(SinglePickValue(value="no")),
                },
            ),
        ],
        structure=SpecStructure(
            root=StructureNode(
                kind="transform",
                criterion_id="c_syntenic_orthologs_tgme49",
                inputs=[StructureNode(kind="leaf", criterion_id="c_signal_peptide")],
            )
        ),
    )


def _problems(
    held: list[Constraint], spec: OperationalSpec, marks: DataMarks | None = None
) -> tuple[str, ...]:
    domain = StrategyDomainState(requirements=held, data_marks=marks or DataMarks())
    unmet = unmet_requirements(pipeline_state(domain=domain), None, spec)
    return tuple(p.sentence for p in requirements_no_step_meets(unmet, held).found)


def test_a_stated_requirement_no_step_meets_is_named_plainly() -> None:
    problems = _problems(_HELD, _recorded_x5())

    assert problems == (_UNMET,)


def test_a_requirement_the_researcher_dropped_does_not_block() -> None:
    held = [_ORGANISM, _SIGNAL]

    assert _problems(held, _recorded_x5()) == ()


def test_it_blocks_the_answer() -> None:
    grounded = {g.constraint.id: g for g in ground_against_spec(_HELD, _recorded_x5())}

    assert (grounded[_SYNTENIC.id].blocks, grounded[_SIGNAL.id].blocks) == (
        True,
        False,
    )


async def test_it_blocks_the_build() -> None:
    domain = StrategyDomainState(requirements=_HELD, operational_spec=_recorded_x5())
    deps = lead_deps(pipeline_state("veupathdb", domain=domain))

    with pytest.raises(ProblemsRefusal) as refused:
        await build_the_spec(deps, call_id="call_build")

    assert _UNMET in str(refused.value)


def test_the_answer_states_it_plainly() -> None:
    assert (
        "The requirement 'syntenic orthologs in Toxoplasma gondii ME49' is not met "
        "by any step."
    ) in unmet_requirement_message(("syntenic orthologs in Toxoplasma gondii ME49",))


def _adopted() -> OperationalSpec:
    """A separation offer's tree: its leaf states the signal peptide and links nothing."""
    return OperationalSpec(
        criteria=[
            Criterion(
                id="cand_sp",
                text="Signal Peptide Prediction",
                search_name="GenesWithSignalPeptide",
                record_class="transcript",
                role="seed",
            )
        ],
        structure=SpecStructure(
            root=StructureNode(kind="leaf", criterion_id="cand_sp")
        ),
    )


def test_a_requirement_the_steps_values_cannot_judge_does_not_block() -> None:
    grounded = ground_against_spec([_SIGNAL], _adopted())

    assert (
        _problems([_SIGNAL], _adopted()),
        grounded[0].blocks,
    ) == (
        (),
        False,
    )


def test_orthologs_no_step_carries_the_records_to_block() -> None:
    assert _problems([_SYNTENIC], _adopted()) == (
        (
            "The requirement 'syntenic orthologs in Toxoplasma gondii ME49' is not met "
            "by any step: asked orthologs in Toxoplasma gondii ME49, and no step of the "
            "strategy carries records to orthologs."
        ),
    )


_TG = "Toxoplasma gondii ME49"
PF3D7 = "Plasmodium falciparum 3D7"
_PV = "Plasmodium vivax P01"


def _orthologs_in(organism: str) -> Constraint:
    return Constraint(
        id=f"r_{organism}",
        kind=ConstraintKind.ORTHOLOG,
        requested_value=f"orthologs in {organism}",
        label=f"orthologs in {organism}",
        source=ConstraintSource.USER_EXPLICIT,
        quote=f"orthologs in {organism}",
        value=OrthologValue(organisms=[organism]),
    )


def _step_to(cid: str, organism: str, search: str, role: CriterionRole) -> Criterion:
    return Criterion(
        id=cid,
        text=f"orthologs in {organism}",
        search_name=search,
        record_class="transcript",
        role=role,
        organism_param="organism",
        resolved_params={"organism": _bound(MultiPickValue(values=[organism]))},
    )


def test_two_unlinked_ortholog_steps_meet_each_their_own_requirement() -> None:
    spec = OperationalSpec(
        criteria=[
            _step_to("c_tg", _TG, "GenesByOrthologs", "transform"),
            _step_to("c_pv", _PV, "GenesByOrthologs", "transform"),
        ]
    )
    held = [_orthologs_in(_TG), _orthologs_in(_PV)]

    grounded = ground_against_spec(held, spec)

    assert [(g.status, g.blocks) for g in grounded] == [
        (ConstraintStatus.GROUNDED, False),
        (ConstraintStatus.GROUNDED, False),
    ]
    assert _problems(held, spec) == ()


_PATTERN = "GenesByOrthologPattern"


def _pattern_tree() -> PhyleticTree:
    recorded = WDKSearchResponse.model_validate(
        load_recorded("search_genes_by_ortholog_pattern").json_body()
    )
    tree = phyletic_tree_of(recorded.search_data.parameters or [])
    assert tree is not None
    return tree


def _adopted_pattern() -> OperationalSpec:
    """A separation offer's pattern step: its own codes, no link, nothing decoded."""
    return OperationalSpec(
        criteria=[
            Criterion(
                id="cand_pattern",
                text="genes with orthologs in P. vivax",
                search_name=_PATTERN,
                record_class="transcript",
                role="seed",
                resolved_params={"included_species": _bound(StringValue(value="pviv"))},
            )
        ]
    )


def test_an_adopted_pattern_step_meets_orthologs_through_its_own_codes() -> None:
    sal1 = "Plasmodium vivax Sal-1"
    marks = DataMarks(trees={_PATTERN: _pattern_tree()})

    [met] = ground_against_spec([_orthologs_in(sal1)], _adopted_pattern(), marks=marks)
    [unmet] = ground_against_spec([_orthologs_in(_TG)], _adopted_pattern(), marks=marks)

    assert [(g.status, g.blocks) for g in (met, unmet)] == [
        (ConstraintStatus.GROUNDED, False),
        (ConstraintStatus.SUBSTITUTED, True),
    ]


def test_a_pattern_step_whose_tree_is_not_read_blocks_nothing() -> None:
    [held] = ground_against_spec([_orthologs_in(_TG)], _adopted_pattern())

    assert (held.status, held.blocks) == (ConstraintStatus.NOT_VERIFIED, False)


def test_two_unnumbered_unmet_requirements_take_two_refusal_keys() -> None:
    unmet = [
        GroundedConstraint(
            constraint=Constraint(
                id=f"r_{word}",
                kind=ConstraintKind.PROPERTY,
                requested_value=word,
                label=word,
                source=ConstraintSource.USER_EXPLICIT,
            ),
            status=ConstraintStatus.UNGROUNDABLE,
            note="no criterion links it",
        )
        for word in ("secreted", "essential")
    ]

    found = requirements_no_step_meets(unmet, [_ORGANISM]).found

    assert [p.key.criterion for p in found] == ["r_secreted", "r_essential"]
