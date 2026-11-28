from __future__ import annotations

from strategist.ai.graph._lead_reading import _reader_input
from strategist.ai.graph.state import StrategyDomainState
from strategist.domain.strategy.constraints import (
    Constraint,
    ConstraintKind,
    ConstraintSource,
)
from strategist.tests.unit.ai.lead.conftest import (
    lead_deps,
    pipeline_state,
    requirement,
)


def test_the_reader_is_given_each_held_requirement_under_its_number() -> None:
    genes = Constraint(
        kind=ConstraintKind.RECORD_TYPE,
        label="record type",
        requested_value="genes",
        source=ConstraintSource.ASSUMED,
    )
    assumed = requirement(ConstraintKind.ORGANISM, "organism", "Plasmodium").model_copy(
        update={"source": ConstraintSource.ASSUMED}
    )
    held = [
        genes,
        assumed,
        requirement(ConstraintKind.FOLD_CHANGE, "fold change", "at least 2-fold"),
        requirement(ConstraintKind.PROPERTY, "localisation", "signal peptide"),
    ]
    message = "Drop the fold change."
    state = pipeline_state(
        "plasmodb",
        user_prompt=message,
        domain=StrategyDomainState(requirements=held),
    )

    read = _reader_input(
        state,
        lead_deps(state),
        message,
        {"transcript": "Genes"},
        ["Plasmodium falciparum 3D7"],
    )

    assert (read.record_classes, read.organisms) == (
        {"transcript": "Genes"},
        ["Plasmodium falciparum 3D7"],
    )
    assert read.held == {
        "R1": "fold_change: at least 2-fold",
        "R2": "property: signal peptide",
        "R3": "record_type: genes",
    }
