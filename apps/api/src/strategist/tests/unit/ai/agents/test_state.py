"""``AgentToolState``: the discovery registry, the params a criterion bound, and
the entries each lookup matched."""

from __future__ import annotations

from veupathdb.domain.parameters import (
    PhrasingMatch,
    VocabLookup,
)
from veupathdb.domain.strategy import CombineOp

from strategist.ai.agents.lookup_record import LookupRecord
from strategist.ai.agents.state import (
    AgentToolState,
    SearchOverview,
)
from strategist.domain.strategy.operational_spec import (
    Criterion,
    OpenSlot,
    OperationalSpec,
    SpecStructure,
    StructureNode,
)
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import suite_search


def test_a_search_overview_carries_no_selection_verdict() -> None:
    """No field records a verdict on a search: nothing writes one."""
    absent = {
        "selection_status",
        "rationale",
        "selection_reason",
        "confidence",
        "param_hints",
        "decided",
    }
    assert absent.isdisjoint(SearchOverview.model_fields)
    assert not hasattr(AgentToolState, "decided_search_names")
    assert not hasattr(AgentToolState, "selected_search_names")


def _matched(term: str, values: list[str]) -> VocabLookup:
    return VocabLookup(
        terms=[term],
        matches=[
            PhrasingMatch(term=term, phrasing=term, reach="phrase", values=values)
        ],
    )


def test_the_lookups_of_one_parameter_hold_every_entry_they_matched() -> None:
    st = AgentToolState()

    st.record_lookup(
        "GenesByInterproDomain", "domain_typeahead", _matched("OBP", ["PF01395"]), ()
    )
    st.record_lookup(
        "GenesByInterproDomain",
        "domain_typeahead",
        _matched("PBP/GOBP", ["PF22651"]),
        (),
    )
    st.record_lookup(
        "GenesByInterproDomain", "domain_typeahead", VocabLookup(terms=["x"]), ()
    )

    assert st.looked_up == {
        ("GenesByInterproDomain", "domain_typeahead"): LookupRecord(
            matched={"PF01395": "OBP", "PF22651": "PBP/GOBP"}
        )
    }


def _spec_of_three() -> OperationalSpec:
    """Three criteria under one combine, with an open slot on the last."""
    return OperationalSpec(
        goal="kinases",
        criteria=[
            Criterion(id="step_a", text="kinase domain", search_name="GenesByInterpro"),
            Criterion(id="step_b", text="GO term", search_name="GenesByGoTerm"),
            Criterion(id="step_c", text="SNP filter", search_name="GenesBySnps"),
        ],
        open_slots=[OpenSlot(criterion_id="step_c", param_name="organism")],
        structure=SpecStructure(
            root=StructureNode(
                kind="combine",
                operator=CombineOp.INTERSECT,
                inputs=[
                    StructureNode(kind="leaf", criterion_id="step_a"),
                    StructureNode(kind="leaf", criterion_id="step_b"),
                    StructureNode(kind="leaf", criterion_id="step_c"),
                ],
            )
        ),
    )


def test_a_deleted_step_takes_its_criterion_slot_and_structure_node() -> None:
    state = AgentToolState(operational_spec_draft=_spec_of_three())

    state.drop_criteria_for_steps(["step_c", "step_combine"])

    spec = state.operational_spec_draft
    assert [c.id for c in spec.criteria] == ["step_a", "step_b"]
    assert spec.open_slots == []
    assert spec.structure is not None
    assert [n.criterion_id for n in spec.structure.root.inputs] == [
        "step_a",
        "step_b",
    ]


def test_deleting_every_criterion_leaves_no_structure() -> None:
    state = AgentToolState(operational_spec_draft=_spec_of_three())

    state.drop_criteria_for_steps(["step_a", "step_b", "step_c"])

    assert state.operational_spec_draft.criteria == []
    assert state.operational_spec_draft.structure is None


def test_a_transform_over_a_deleted_input_goes_with_it() -> None:
    spec = _spec_of_three()
    spec.structure = SpecStructure(
        root=StructureNode(
            kind="transform",
            criterion_id="step_a",
            inputs=[StructureNode(kind="leaf", criterion_id="step_b")],
        )
    )
    state = AgentToolState(operational_spec_draft=spec)

    state.drop_criteria_for_steps(["step_b"])

    pruned = state.operational_spec_draft
    assert pruned.structure is None
    assert [c.id for c in pruned.criteria] == ["step_c"]


def _seed_and_transform() -> OperationalSpec:
    """A seed leaf with a transform over it, the shape a draft build states."""
    return OperationalSpec(
        goal="orthologs of the signal peptide genes",
        criteria=[
            Criterion(
                id="step_3fa0e628",
                text="predicted signal peptide",
                search_name="GenesBySignalPeptide",
                role="seed",
            ),
            Criterion(
                id="orthologs",
                text="orthologs in Plasmodium falciparum 3D7",
                search_name="GenesByOrthologs",
                role="transform",
            ),
        ],
        structure=SpecStructure(
            root=StructureNode(
                kind="transform",
                criterion_id="orthologs",
                inputs=[StructureNode(kind="leaf", criterion_id="step_3fa0e628")],
            )
        ),
    )


def test_a_transform_whose_step_left_collapses_to_its_input() -> None:
    state = AgentToolState(operational_spec_draft=_seed_and_transform())

    state.drop_criteria_for_steps(["orthologs"])

    spec = state.operational_spec_draft
    assert [c.id for c in spec.criteria] == ["step_3fa0e628"]
    assert spec.structure is not None
    assert spec.structure.root.kind == "leaf"
    assert spec.structure.root.criterion_id == "step_3fa0e628"


def test_a_parameter_read_as_site_set_this_pass_is_set_by_the_site() -> None:
    state = AgentToolState()
    state.record_read(
        "GenesByText",
        sheet_of(list(suite_search("search_genes_by_text").parameters or [])),
    )

    assert (
        state.sets_the_site("GenesByText", "document_type"),
        state.sets_the_site("GenesByText", "text_expression"),
        state.sets_the_site("GenesByLocation", "document_type"),
    ) == (True, False, False)
