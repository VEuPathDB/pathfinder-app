from __future__ import annotations

from collections.abc import Collection, Mapping

import pytest
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.agents.state import AgentToolState
from strategist.domain.strategy.operational_spec import SpecStructure, StructureNode
from strategist.domain.strategy.organism_remedy import OrthologyReach
from strategist.domain.strategy.organism_scope import SiteTaxa
from strategist.services.strategies import organism_params
from strategist.services.strategies.organism_params import refreshed_reach
from strategist.tests._support.orthology_mappings import (
    BRADYZOITE,
    GT1,
    ME49,
    experiment,
    intersected,
    kinases,
    leaf,
    organism_requirement,
    reach,
)

_ORTHOLOGS = StructureNode(
    kind="transform", criterion_id="c_stage_orthologs", inputs=[leaf("c_stage")]
)


def _held() -> AgentToolState:
    return AgentToolState(
        operational_spec_draft=intersected(kinases(ME49), experiment(BRADYZOITE, ME49)),
        orthology_reach=reach(),
        stated_requirements=[organism_requirement(GT1)],
    )


def _combined(operator: CombineOp, *inputs: StructureNode) -> StructureNode:
    return StructureNode(kind="combine", operator=operator, inputs=list(inputs))


def test_an_edit_that_rebinds_the_organism_without_restating_the_tree_is_carried() -> (
    None
):
    state = _held()

    state.frame_set_criterion(kinases(GT1))

    assert state.operational_spec_draft.structure == SpecStructure(
        root=_combined(CombineOp.INTERSECT, leaf("c_kinase"), _ORTHOLOGS)
    )


def test_a_later_structure_that_no_longer_needs_the_transform_drops_it() -> None:
    state = _held()
    state.frame_set_criterion(kinases(GT1))

    state.frame_set_structure(
        SpecStructure(
            root=_combined(CombineOp.UNION, leaf("c_kinase"), leaf("c_stage"))
        )
    )

    draft = state.operational_spec_draft
    assert [c.id for c in draft.criteria] == ["c_stage", "c_kinase"]
    assert draft.structure == SpecStructure(
        root=_combined(CombineOp.UNION, leaf("c_kinase"), leaf("c_stage"))
    )


def test_a_rebind_back_to_the_experiment_s_strain_drops_the_transform() -> None:
    state = _held()
    state.frame_set_criterion(kinases(GT1))

    state.frame_set_criterion(kinases(ME49))

    assert [c.id for c in state.operational_spec_draft.criteria] == [
        "c_stage",
        "c_kinase",
    ]


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    asked: list[str] = []

    async def _taxa(site_id: str, marks: Mapping[str, str]) -> SiteTaxa:
        asked.append(f"taxa:{site_id}:{sorted(marks)}")
        return SiteTaxa()

    async def _sheets(
        *, site_id: str, search_names: Collection[str]
    ) -> dict[str, list[ParameterInfo]]:
        asked.append(f"sheets:{site_id}:{sorted(search_names)}")
        return {}

    monkeypatch.setattr(organism_params, "organism_taxa", _taxa)
    monkeypatch.setattr(organism_params, "published_parameters_of_searches", _sheets)
    return asked


async def test_a_draft_of_one_organism_reads_nothing(reads: list[str]) -> None:
    held = reach()
    spec = intersected(kinases(ME49), experiment(BRADYZOITE, ME49))

    assert await refreshed_reach("toxodb", spec, held) == held
    assert reads == []


async def test_a_draft_of_two_strains_reads_the_tree_and_the_transform(
    reads: list[str],
) -> None:
    spec = intersected(kinases(GT1), experiment(BRADYZOITE, ME49))

    found = await refreshed_reach("toxodb", spec, reach())

    assert found == OrthologyReach()
    assert reads == [
        "sheets:toxodb:['GenesByOrthologs']",
        "taxa:toxodb:['GenesByInterproDomain']",
    ]
