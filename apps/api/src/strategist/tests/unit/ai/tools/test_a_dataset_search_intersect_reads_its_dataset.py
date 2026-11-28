"""``set_structure`` reads the organism of a search that marks no organism
parameter from the one dataset that names it."""

from __future__ import annotations

from collections.abc import Collection

import pytest
from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.parameters import MultiPickValue, StringValue
from veupathdb.domain.strategy import CombineOp
from veupathdb_mcp.catalog import ParameterInfo, format_param_info_typed

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone.frame_structure import set_structure
from strategist.domain.strategy.operational_spec import Criterion, StructureNode
from strategist.services.strategies import organism_params
from strategist.tests._support.bound_values import bound
from strategist.tests._support.organism_reads import (
    serve_organism_reads,
    serve_organism_trees,
)
from strategist.tests._support.orthology_mappings import (
    BRADYZOITE,
    GT1,
    ME49,
    experiment,
    kinases,
)
from strategist.tests._support.recorded_searches import suite_search
from strategist.tests.unit.ai.tools.conftest import agent_run_context


def _ctx(state: AgentToolState) -> RunContext[AgentDeps]:
    return agent_run_context(agent_state=state)


def _leaf(criterion_id: str) -> StructureNode:
    return StructureNode(kind="leaf", criterion_id=criterion_id)


def _intersect(*inputs: StructureNode) -> StructureNode:
    return StructureNode(
        kind="combine", operator=CombineOp.INTERSECT, inputs=list(inputs)
    )


def _transform(criterion_id: str, source: StructureNode) -> StructureNode:
    return StructureNode(kind="transform", criterion_id=criterion_id, inputs=[source])


_ORTHOLOGS = suite_search("search_genes_by_orthologs_toxodb")


def _serve_the_orthology_sheet(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _sheets(
        *, site_id: str, search_names: Collection[str]
    ) -> dict[str, list[ParameterInfo]]:
        del site_id
        sheet = format_param_info_typed(
            _ORTHOLOGS.parameters or [], organism="organism"
        )
        return dict.fromkeys(search_names, sheet)

    monkeypatch.setattr(organism_params, "published_parameters_of_searches", _sheets)


def _serve_no_sheet(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _sheets(
        *, site_id: str, search_names: Collection[str]
    ) -> dict[str, list[ParameterInfo]]:
        del site_id, search_names
        return {}

    monkeypatch.setattr(organism_params, "published_parameters_of_searches", _sheets)


def _drafted_root(state: AgentToolState) -> StructureNode:
    structure = state.operational_spec_draft.structure
    assert structure is not None
    return structure.root


def _signal_peptide(criterion_id: str, organism: str) -> Criterion:
    return Criterion(
        id=criterion_id,
        text=f"{organism} genes that have a predicted signal peptide",
        search_name="GenesWithSignalPeptide",
        role="seed",
        organism_param="organism",
        resolved_params=bound({"organism": MultiPickValue(values=[organism])}),
    )


def _dataset_search(criterion_id: str, search_name: str, organism: str) -> Criterion:
    """A percentile search as its site publishes it: no organism parameter, and
    the organism of the one dataset that names it."""
    return Criterion(
        id=criterion_id,
        text=f"{organism} genes above the 80th expression percentile",
        search_name=search_name,
        role="filter",
        dataset_organisms=[organism],
        resolved_params=bound({"min_expression_percentile": StringValue(value="80")}),
    )


_OOCYSTS = "GenesByRNASeqchomTU502_Widmer_oocysts_ebi_rnaSeq_RSRCPercentile"
_TROPHOZOITES = (
    "GenesByRNASeqehisHM1IMSS_Trophozoite_transcriptome_ebi_rnaSeq_RSRCPercentile"
)


class TestAnIntersectWithADatasetSearch:
    """A search that marks no organism parameter runs on its dataset's organism."""

    @pytest.mark.asyncio
    async def test_a_dataset_search_of_another_species_waits_for_the_card(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_trees(monkeypatch, {})
        serve_organism_reads(monkeypatch, ["Cryptosporidium meleagridis strain UKMEL1"])
        _serve_the_orthology_sheet(monkeypatch)
        st = AgentToolState()
        st.frame_set_criterion(
            _signal_peptide("c_sp", "Cryptosporidium meleagridis strain UKMEL1")
        )
        st.frame_set_criterion(
            _dataset_search("c_oocysts", _OOCYSTS, "Cryptosporidium hominis TU502")
        )

        await set_structure(
            _ctx(st),
            root=_intersect(_leaf("c_sp"), _leaf("c_oocysts")),
        )

        assert _drafted_root(st) == _intersect(_leaf("c_sp"), _leaf("c_oocysts"))
        assert [c.id for c in st.operational_spec_draft.criteria] == [
            "c_sp",
            "c_oocysts",
        ]

    @pytest.mark.asyncio
    async def test_a_sibling_strain_experiment_is_carried_by_orthology(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_trees(monkeypatch, {})
        serve_organism_reads(monkeypatch, [GT1])
        _serve_the_orthology_sheet(monkeypatch)
        st = AgentToolState()
        st.frame_set_criterion(kinases(GT1))
        st.frame_set_criterion(experiment(BRADYZOITE, ME49))

        await set_structure(
            _ctx(st), root=_intersect(_leaf("c_kinase"), _leaf("c_stage"))
        )

        assert _drafted_root(st) == _intersect(
            _leaf("c_kinase"), _transform("c_stage_orthologs", _leaf("c_stage"))
        )

    @pytest.mark.asyncio
    async def test_a_dataset_search_is_refused_where_the_site_has_no_transform(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_trees(monkeypatch, {})
        _serve_no_sheet(monkeypatch)
        st = AgentToolState()
        st.frame_set_criterion(
            _signal_peptide("c_sp", "Cryptosporidium meleagridis strain UKMEL1")
        )
        st.frame_set_criterion(
            _dataset_search("c_oocysts", _OOCYSTS, "Cryptosporidium hominis TU502")
        )

        with pytest.raises(ModelRetry) as exc:
            await set_structure(
                _ctx(st),
                root=_intersect(_leaf("c_sp"), _leaf("c_oocysts")),
            )

        assert str(exc.value) == (
            "The structure is refused: Cannot INTERSECT steps with different "
            "organism scopes (Cryptosporidium meleagridis strain UKMEL1 vs "
            "Cryptosporidium hominis TU502). Gene IDs from different organisms never "
            "match, so this always returns 0 results. The "
            f"{_OOCYSTS} search runs on an experiment of Cryptosporidium hominis "
            "TU502, and no parameter changes that organism. Map that side to "
            "Cryptosporidium meleagridis strain UKMEL1 with a GenesByOrthologs "
            "transform. Nothing was recorded."
        )
        assert st.operational_spec_draft.structure is None
        assert [c.id for c in st.operational_spec_draft.criteria] == [
            "c_sp",
            "c_oocysts",
        ]

    @pytest.mark.asyncio
    async def test_a_dataset_search_of_the_same_organism_is_written(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_reads(monkeypatch, ["Entamoeba histolytica HM-1:IMSS"])
        st = AgentToolState()
        st.frame_set_criterion(
            Criterion(
                id="c_go",
                text="Entamoeba histolytica HM-1:IMSS cysteine-type peptidases",
                search_name="GenesByGoTerm",
                role="seed",
                organism_param="organism",
                resolved_params=bound(
                    {
                        "organism": MultiPickValue(
                            values=["Entamoeba histolytica HM-1:IMSS"]
                        )
                    }
                ),
            )
        )
        st.frame_set_criterion(
            _dataset_search(
                "c_trophozoites", _TROPHOZOITES, "Entamoeba histolytica HM-1:IMSS"
            )
        )

        await set_structure(
            _ctx(st),
            root=_intersect(_leaf("c_go"), _leaf("c_trophozoites")),
        )

        assert _drafted_root(st).operator == CombineOp.INTERSECT
