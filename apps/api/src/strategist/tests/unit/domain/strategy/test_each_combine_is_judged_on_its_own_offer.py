from __future__ import annotations

from veupathdb.domain.strategy import CombineOp

from strategist.domain.strategy.operational_spec import (
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.domain.strategy.validate import unoffered_refusal
from strategist.tests._support.orthology_mappings import (
    LIVER,
    PBANKA,
    PF3D7,
    PVP01,
    experiment,
    kinases,
    leaf,
    reach,
    signal_peptides,
)


def _combine(operator: CombineOp, *inputs: StructureNode) -> StructureNode:
    return StructureNode(kind="combine", operator=operator, inputs=list(inputs))


def _spec() -> OperationalSpec:
    offered = _combine(CombineOp.INTERSECT, leaf("c_kinase"), leaf("c_stage"))
    unoffered = _combine(
        CombineOp.INTERSECT, leaf("c_pf"), leaf("c_pv"), leaf("c_pv_too")
    )
    return OperationalSpec(
        criteria=[
            kinases(PF3D7),
            experiment(LIVER, PBANKA),
            signal_peptides("c_pf", PF3D7),
            signal_peptides("c_pv", PVP01),
            signal_peptides("c_pv_too", PVP01),
        ],
        structure=SpecStructure(root=_combine(CombineOp.UNION, offered, unoffered)),
    )


def test_a_combine_with_no_offer_is_refused_beside_one_with_an_offer() -> None:
    refusal = unoffered_refusal(_spec(), reach())

    assert (refusal or "").split(". ")[0] == (
        f"Cannot INTERSECT steps with different organism scopes ({PF3D7} vs {PVP01})"
    )


def test_a_combine_with_an_offer_alone_is_not_refused() -> None:
    spec = _spec()
    assert spec.structure is not None
    alone = spec.model_copy(
        update={"structure": SpecStructure(root=spec.structure.root.inputs[0])}
    )

    assert [unoffered_refusal(alone, reach())] == [None]
