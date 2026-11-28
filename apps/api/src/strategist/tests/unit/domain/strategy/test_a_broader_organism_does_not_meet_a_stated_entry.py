"""An organism requirement is met by its entry or entries under it, never a broader node."""

from __future__ import annotations

from veupathdb.domain.parameters import MultiPickValue

from strategist.domain.organism_checks import (
    CountedOrganisms,
    OrganismAsked,
    OrganismCount,
    organism_check,
)
from strategist.domain.strategy.constraint_grounding import ground_against_spec
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
    ConstraintStatus,
    OrganismValue,
)
from strategist.domain.strategy.data_marks import DataMarks
from strategist.domain.strategy.operational_spec import (
    BoundValue,
    Criterion,
    OperationalSpec,
    RequirementLink,
)
from strategist.domain.strategy.organism_scope import SelectedOrganisms, SiteTaxa

PF3 = "Plasmodium falciparum 3D7"
SPECIES = "Plasmodium falciparum"
LAVERANIA = "Laverania"
_STRAINS = frozenset({PF3, "Plasmodium falciparum 7G8", "Plasmodium falciparum Dd2"})
_TREE = {SPECIES: _STRAINS, LAVERANIA: _STRAINS | {"Plasmodium reichenowi CDC"}}
_STRAIN = Constraint(
    id="d4acbf561ea7",
    kind=ConstraintKind.ORGANISM,
    requested_value=PF3,
    label=PF3,
    source=ConstraintSource.USER_EXPLICIT,
    quote=PF3,
    value=OrganismValue(organism=PF3),
)


def _step(organism: str, *, linked: bool = True) -> Criterion:
    return Criterion(
        id=f"c_tm_{organism}",
        text="30 to 99 transmembrane domains",
        search_name="GenesByTransmembraneDomains",
        organism_param="organism",
        answers=(
            [RequirementLink(requirement=_STRAIN.id, param="organism")]
            if linked
            else []
        ),
        resolved_params={
            "organism": BoundValue(
                value=MultiPickValue(values=[organism]), source="stated"
            )
        },
    )


def _bound_on(organism: str) -> OperationalSpec:
    """The n4 step: 30 to 99 transmembrane domains on the organism FRAME bound."""
    return OperationalSpec(criteria=[_step(organism)])


def _grounded(
    spec: OperationalSpec, taxa: dict[str, frozenset[str]] = _TREE
) -> tuple[object, ...]:
    marks = DataMarks(organisms_under=taxa)
    [grounded] = ground_against_spec([_STRAIN], spec, marks=marks)
    return grounded.status, grounded.realized_value, grounded.blocks


def test_the_species_bound_for_a_stated_strain_is_not_the_strain() -> None:
    assert _grounded(_bound_on(SPECIES)) == (
        ConstraintStatus.SUBSTITUTED,
        SPECIES,
        True,
    )


def test_a_clade_above_the_strain_is_broader_whatever_its_name() -> None:
    assert _grounded(_bound_on(LAVERANIA)) == (
        ConstraintStatus.SUBSTITUTED,
        LAVERANIA,
        True,
    )


def test_a_species_over_the_strain_alone_is_not_broader() -> None:
    assert _grounded(_bound_on(SPECIES), {SPECIES: frozenset({PF3})}) == (
        ConstraintStatus.GROUNDED,
        None,
        False,
    )


def test_a_broader_node_on_a_step_that_does_not_link_it_meets_it() -> None:
    spec = OperationalSpec(criteria=[_step(PF3), _step(SPECIES, linked=False)])

    assert _grounded(spec) == (ConstraintStatus.GROUNDED, PF3, False)


def test_the_stated_strain_bound_meets_it() -> None:
    [grounded] = ground_against_spec([_STRAIN], _bound_on(PF3))

    assert (grounded.status, grounded.realized_value) == (
        ConstraintStatus.GROUNDED,
        PF3,
    )


def test_the_check_reads_the_rows_against_the_stated_entry() -> None:
    taxa = SiteTaxa(
        under={
            SPECIES: frozenset(
                {PF3, "Plasmodium falciparum 7G8", "Plasmodium falciparum Dd2"}
            )
        }
    )
    selected = SelectedOrganisms(entries=frozenset({SPECIES}), taxa=taxa)
    read = CountedOrganisms(
        step="c_tm",
        total=174,
        rows=[
            OrganismCount(organism=PF3, count=9),
            OrganismCount(organism="Plasmodium falciparum 7G8", count=83),
            OrganismCount(organism="Plasmodium falciparum Dd2", count=82),
        ],
    )

    check = organism_check(
        PF3,
        _STRAIN.id,
        selected,
        read,
        asked=OrganismAsked(entry=PF3, named=frozenset({PF3}), linked=True),
    )

    assert (check.status, check.evidence) == (
        "fail",
        (
            "165 of the 174 records of c_tm hold organisms the requirement does "
            "not name: Plasmodium falciparum 7G8 (83), Plasmodium falciparum Dd2 (82)"
        ),
    )
