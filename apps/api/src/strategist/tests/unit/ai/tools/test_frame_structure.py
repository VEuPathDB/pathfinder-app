"""``set_structure`` writes the proposed node tree onto the draft spec."""

from __future__ import annotations

from collections.abc import Collection

import pytest
from pydantic_ai import ModelRetry, RunContext
from veupathdb.domain.parameters import MultiPickValue
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyAst,
    StrategyStepNode,
)
from veupathdb_mcp.catalog import ParameterInfo

from strategist.ai.agents.state import AgentToolState
from strategist.ai.graph.runtime import AgentDeps
from strategist.ai.tools.standalone.frame_structure import (
    SetStructureResult,
    set_structure,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    CriterionRole,
    StructureNode,
)
from strategist.domain.strategy.spec_hydration import spec_from_ast
from strategist.services.strategies import organism_params
from strategist.tests._support.bound_values import bound
from strategist.tests._support.organism_reads import (
    serve_organism_reads,
    serve_organism_trees,
)
from strategist.tests._support.tool_returns import returned
from strategist.tests.unit.ai.tools.conftest import agent_run_context


def _ctx(state: AgentToolState) -> RunContext[AgentDeps]:
    return agent_run_context(agent_state=state)


def _leaf(criterion_id: str) -> StructureNode:
    return StructureNode(kind="leaf", criterion_id=criterion_id)


def _combine(operator: CombineOp, *inputs: StructureNode) -> StructureNode:
    return StructureNode(kind="combine", operator=operator, inputs=list(inputs))


def _drafted_root(state: AgentToolState) -> StructureNode:
    """The root of the structure the draft holds, which each caller has just set."""
    structure = state.operational_spec_draft.structure
    assert structure is not None
    return structure.root


@pytest.mark.asyncio
async def test_set_structure_wires_a_transform_to_its_input() -> None:
    # A search that maps a prior result is a transform node holding that
    # subtree as its input, never a standalone leaf.
    st = AgentToolState()

    await set_structure(
        _ctx(st),
        root=_combine(
            CombineOp.INTERSECT,
            StructureNode(
                kind="transform", criterion_id="c_ortho", inputs=[_leaf("c_seed")]
            ),
            _leaf("c_pf"),
        ),
    )

    root = _drafted_root(st)
    assert root.kind == "combine"
    assert root.operator == CombineOp.INTERSECT
    assert root.inputs[1].criterion_id == "c_pf"
    transform = root.inputs[0]
    assert transform.kind == "transform"
    assert transform.criterion_id == "c_ortho"
    assert transform.inputs[0].criterion_id == "c_seed"


@pytest.mark.asyncio
async def test_set_structure_keeps_each_nodes_own_operator() -> None:
    st = AgentToolState()

    await set_structure(
        _ctx(st),
        root=_combine(
            CombineOp.UNION,
            _combine(CombineOp.INTERSECT, _leaf("c1"), _leaf("c2")),
            _leaf("c3"),
        ),
    )

    root = _drafted_root(st)
    assert root.operator == CombineOp.UNION
    assert root.inputs[1].criterion_id == "c3"
    assert root.inputs[0].operator == CombineOp.INTERSECT


class TestNestedBranches:
    """A left fold cannot express a UNION branch on the secondary input.

    ``(A UNION B) INTERSECT (E UNION F)`` folds left into
    ``((A UNION B INTERSECT E) UNION F)``, which is a different question. WDK
    step trees carry primary AND secondary inputs, so the shape is
    representable end to end.
    """

    @pytest.mark.asyncio
    async def test_a_union_branch_survives_on_the_secondary_input(self) -> None:
        st = AgentToolState()

        await set_structure(
            _ctx(st),
            root=_combine(
                CombineOp.INTERSECT,
                _leaf("kinases"),
                _combine(CombineOp.UNION, _leaf("massspec"), _leaf("derisi")),
            ),
        )

        root = _drafted_root(st)
        assert root.operator == CombineOp.INTERSECT
        branch = root.inputs[1]
        assert branch.kind == "combine"
        assert branch.operator == CombineOp.UNION
        assert [n.criterion_id for n in branch.inputs] == ["massspec", "derisi"]

    @pytest.mark.asyncio
    async def test_a_transform_can_sit_above_a_union_branch(self) -> None:
        st = AgentToolState()

        await set_structure(
            _ctx(st),
            root=StructureNode(
                kind="transform",
                criterion_id="orthologs",
                inputs=[_combine(CombineOp.UNION, _leaf("ec"), _leaf("interpro"))],
            ),
        )

        root = _drafted_root(st)
        assert root.kind == "transform"
        assert root.criterion_id == "orthologs"
        assert root.inputs[0].operator == CombineOp.UNION

    @pytest.mark.asyncio
    async def test_a_single_leaf_is_still_valid(self) -> None:
        st = AgentToolState()

        result = returned(
            await set_structure(_ctx(st), root=_leaf("only")), SetStructureResult
        )

        root = _drafted_root(st)
        assert root.kind == "leaf"
        assert root.criterion_id == "only"
        assert result.criteria_combined == 1

    @pytest.mark.asyncio
    async def test_it_counts_every_criterion_in_the_tree(self) -> None:
        st = AgentToolState()

        result = returned(
            await set_structure(
                _ctx(st),
                root=_combine(
                    CombineOp.INTERSECT,
                    _leaf("a"),
                    _combine(CombineOp.UNION, _leaf("b"), _leaf("c")),
                ),
            ),
            SetStructureResult,
        )

        assert result.criteria_combined == 3


def _bound(criterion_id: str, role: CriterionRole) -> Criterion:
    return Criterion(
        id=criterion_id, text=criterion_id, search_name="GenesByText", role=role
    )


class TestTheTreeAndTheRolesAgree:
    """A criterion that runs on an input step is a transform in both places."""

    @pytest.mark.asyncio
    async def test_a_transform_node_needs_a_transform_criterion(self) -> None:
        st = AgentToolState()
        st.frame_set_criterion(_bound("c_ortho", "filter"))
        st.frame_set_criterion(_bound("c_seed", "seed"))

        with pytest.raises(ModelRetry) as exc:
            await set_structure(
                _ctx(st),
                root=StructureNode(
                    kind="transform", criterion_id="c_ortho", inputs=[_leaf("c_seed")]
                ),
            )

        assert "c_ortho" in str(exc.value)
        assert st.operational_spec_draft.structure is None

    @pytest.mark.asyncio
    async def test_a_transform_criterion_is_not_a_leaf(self) -> None:
        st = AgentToolState()
        st.frame_set_criterion(_bound("c_ortho", "transform"))

        with pytest.raises(ModelRetry) as exc:
            await set_structure(_ctx(st), root=_leaf("c_ortho"))

        assert "c_ortho" in str(exc.value)
        assert st.operational_spec_draft.structure is None

    @pytest.mark.asyncio
    async def test_a_matching_pair_is_written(self) -> None:
        st = AgentToolState()
        st.frame_set_criterion(_bound("c_ortho", "transform"))
        st.frame_set_criterion(_bound("c_seed", "seed"))

        await set_structure(
            _ctx(st),
            root=StructureNode(
                kind="transform", criterion_id="c_ortho", inputs=[_leaf("c_seed")]
            ),
        )

        assert _drafted_root(st).kind == "transform"

    @pytest.mark.asyncio
    async def test_a_hydrated_spec_is_written_unchanged(self) -> None:
        """A resumed strategy re-submits the tree it already has."""
        ast_root = StrategyStepNode(
            id="t",
            search_name="GenesByOrthologs",
            primary_input=StrategyStepNode(
                id="c",
                search_name=COMBINE_SEARCH_NAME,
                operator=CombineOp.INTERSECT,
                primary_input=StrategyStepNode(id="a", search_name="GenesByText"),
                secondary_input=StrategyStepNode(id="b", search_name="GenesByGoTerm"),
            ),
        )
        spec = spec_from_ast(
            StrategyAst(record_type="transcript", root=ast_root),
            goal="kinases",
            listed={},
        )
        st = AgentToolState()
        for criterion in spec.criteria:
            st.frame_set_criterion(criterion)
        hydrated = spec.structure
        assert hydrated is not None

        await set_structure(_ctx(st), root=hydrated.root)

        assert _drafted_root(st) == hydrated.root


def _signal_peptide(criterion_id: str, organism: str) -> Criterion:
    return Criterion(
        id=criterion_id,
        text=f"{organism} genes that have a predicted signal peptide",
        search_name="GenesWithSignalPeptide",
        role="seed",
        organism_param="organism",
        resolved_params=bound({"organism": MultiPickValue(values=[organism])}),
    )


def _serve_no_orthology_sheet(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _sheets(
        *, site_id: str, search_names: Collection[str]
    ) -> dict[str, list[ParameterInfo]]:
        del site_id, search_names
        return {}

    monkeypatch.setattr(organism_params, "published_parameters_of_searches", _sheets)


class TestAnIntersectOfTwoOrganismsIsRefusedBeforeTheBuild:
    """Gene ids of two species never match: the card asks which side to map,
    and a site with no orthology transform refuses the tree."""

    @pytest.mark.asyncio
    async def test_the_two_organism_intersect_waits_for_the_card(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_trees(monkeypatch, {})
        serve_organism_reads(monkeypatch, ["Plasmodium falciparum 3D7"])
        st = AgentToolState()
        st.frame_set_criterion(_signal_peptide("c_pf", "Plasmodium falciparum 3D7"))
        st.frame_set_criterion(_signal_peptide("c_pv", "Plasmodium vivax P01"))
        tree = _combine(CombineOp.INTERSECT, _leaf("c_pf"), _leaf("c_pv"))

        await set_structure(_ctx(st), root=tree)

        assert _drafted_root(st) == tree

    @pytest.mark.asyncio
    async def test_the_two_organism_intersect_is_refused_without_a_transform(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_trees(monkeypatch, {})
        _serve_no_orthology_sheet(monkeypatch)
        st = AgentToolState()
        st.frame_set_criterion(_signal_peptide("c_pf", "Plasmodium falciparum 3D7"))
        st.frame_set_criterion(_signal_peptide("c_pv", "Plasmodium vivax P01"))

        with pytest.raises(ModelRetry) as exc:
            await set_structure(
                _ctx(st),
                root=_combine(CombineOp.INTERSECT, _leaf("c_pf"), _leaf("c_pv")),
            )

        assert str(exc.value) == (
            "The structure is refused: Cannot INTERSECT steps with different "
            "organism scopes (Plasmodium falciparum 3D7 vs Plasmodium vivax P01). "
            "Gene IDs from different organisms never match, so this always returns "
            "0 results. Scope every seed to one organism: Plasmodium falciparum "
            "3D7 or Plasmodium vivax P01. Nothing was recorded."
        )
        assert st.operational_spec_draft.structure is None
        assert not st.operational_spec_draft.ready_to_build

    @pytest.mark.asyncio
    async def test_a_union_of_two_organisms_is_written(self) -> None:
        st = AgentToolState()
        st.frame_set_criterion(_signal_peptide("c_pf", "Plasmodium falciparum 3D7"))
        st.frame_set_criterion(_signal_peptide("c_pv", "Plasmodium vivax P01"))

        await set_structure(
            _ctx(st),
            root=_combine(CombineOp.UNION, _leaf("c_pf"), _leaf("c_pv")),
        )

        assert _drafted_root(st).operator == CombineOp.UNION

    @pytest.mark.asyncio
    async def test_an_intersect_above_the_orthology_transform_is_written(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        serve_organism_reads(monkeypatch, ["Plasmodium vivax P01"])
        st = AgentToolState()
        st.frame_set_criterion(_signal_peptide("c_pf", "Plasmodium falciparum 3D7"))
        st.frame_set_criterion(_signal_peptide("c_pv", "Plasmodium vivax P01"))
        st.frame_set_criterion(
            Criterion(
                id="c_to_pv",
                text="their orthologs in Plasmodium vivax P01",
                search_name="GenesByOrthologs",
                role="transform",
                organism_param="organism",
                resolved_params=bound(
                    {"organism": MultiPickValue(values=["Plasmodium vivax P01"])}
                ),
            )
        )

        await set_structure(
            _ctx(st),
            root=_combine(
                CombineOp.INTERSECT,
                StructureNode(
                    kind="transform", criterion_id="c_to_pv", inputs=[_leaf("c_pf")]
                ),
                _leaf("c_pv"),
            ),
        )

        assert _drafted_root(st).operator == CombineOp.INTERSECT
