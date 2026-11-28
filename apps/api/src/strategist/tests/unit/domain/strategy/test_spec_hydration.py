"""Reconstructing an OperationalSpec from the strategy that already exists.

The persisted AST holds the searches and the parameter values, so a thread
whose spec is missing can describe its own strategy without asking anyone.
"""

from __future__ import annotations

import pytest
from veupathdb.domain.parameters import (
    MultiPickValue,
    NumberValue,
    StringValue,
)
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyAst,
    StrategyStepNode,
    walk,
)

from strategist.domain.strategy.operational_spec import (
    BoundValue,
    OperationalSpec,
)
from strategist.domain.strategy.spec_hydration import (
    site_set_params_dropped,
    spec_from_ast,
)
from strategist.domain.strategy.spec_tree import (
    build_step_tree,
)
from strategist.tests._support.sheets import visible_sheet


def _step_tree(spec: OperationalSpec) -> StrategyStepNode:
    return build_step_tree(spec)


def _text_leaf() -> StrategyStepNode:
    return StrategyStepNode(
        id="step_text",
        search_name="GenesByText",
        parameters={"text_expression": StringValue(value="protease")},
        display_name="genes matching protease",
    )


def _taxon_leaf() -> StrategyStepNode:
    return StrategyStepNode(
        id="step_taxon",
        search_name="GenesByTaxon",
        parameters={"organism": MultiPickValue(values=["Plasmodium"])},
        display_name="Plasmodium genes",
    )


def _expression_leaf(percentile: float) -> StrategyStepNode:
    return StrategyStepNode(
        id="step_expr",
        search_name="GenesByRNASeqEvidence",
        parameters={"min_expression_percentile": NumberValue(value=percentile)},
        display_name="highly expressed genes",
    )


def _three_leaf_ast(percentile: float = 90) -> StrategyAst:
    inner = StrategyStepNode(
        search_name=COMBINE_SEARCH_NAME,
        id="step_join1",
        operator=CombineOp.INTERSECT,
        primary_input=_text_leaf(),
        secondary_input=_taxon_leaf(),
    )
    root = StrategyStepNode(
        search_name=COMBINE_SEARCH_NAME,
        id="step_join2",
        operator=CombineOp.INTERSECT,
        primary_input=inner,
        secondary_input=_expression_leaf(percentile),
    )
    return StrategyAst(record_type="transcript", root=root, name="kinase hunt")


_LISTED = {
    "GenesByText": "transcript",
    "GenesByTaxon": "transcript",
    "GenesByRNASeqEvidence": "transcript",
}


def _params_by_search(root: StrategyStepNode) -> dict[str, dict[str, object]]:
    return {
        node.search_name: dict(node.parameters)
        for node in walk(root)
        if node.search_name != COMBINE_SEARCH_NAME
    }


class TestTheValuesSurvive:
    def test_reconstructed_criteria_carry_the_hand_edited_value(self) -> None:
        spec = spec_from_ast(
            _three_leaf_ast(percentile=90), goal="find kinases", listed={}
        )

        criterion = next(c for c in spec.criteria if c.id == "step_expr")
        assert criterion.param_values["min_expression_percentile"] == NumberValue(
            value=90
        )

    def test_the_parameters_are_copied_not_shared(self) -> None:
        ast = _three_leaf_ast()

        spec = spec_from_ast(ast, goal="g", listed={})

        criterion = next(c for c in spec.criteria if c.id == "step_taxon")
        criterion.resolved_params.pop("organism")
        assert "organism" in _params_by_search(ast.root)["GenesByTaxon"]

    def test_reconstructed_spec_is_buildable(self) -> None:
        ast = _three_leaf_ast()

        spec = spec_from_ast(ast, goal="find kinases", listed={})
        built = _params_by_search(_step_tree(spec))

        assert built == _params_by_search(ast.root)


class TestTheCriteriaAddressTheSteps:
    def test_criterion_ids_are_step_ids(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        assert {c.id for c in spec.criteria} == {
            "step_text",
            "step_taxon",
            "step_expr",
        }

    def test_combine_node_produces_no_criterion(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        assert len(spec.criteria) == 3

    def test_a_combine_node_carries_its_operator_and_no_criterion_id(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        assert spec.structure is not None
        root = spec.structure.root
        assert root.kind == "combine"
        assert root.operator == CombineOp.INTERSECT
        assert root.criterion_id is None


class TestTheRolesFollowTheTree:
    def test_transform_role_is_derived_from_one_input(self) -> None:
        root = StrategyStepNode(
            id="step_ortho",
            search_name="GenesByOrthologs",
            parameters={"organism": MultiPickValue(values=["Pvivax"])},
            primary_input=_text_leaf(),
        )
        ast = StrategyAst(record_type="transcript", root=root)

        spec = spec_from_ast(ast, goal="g", listed={})

        criterion = next(c for c in spec.criteria if c.id == "step_ortho")
        assert criterion.role == "transform"
        assert spec.structure is not None
        assert spec.structure.root.kind == "transform"
        assert spec.structure.root.criterion_id == "step_ortho"
        assert spec.structure.root.inputs[0].criterion_id == "step_text"

    def test_the_deepest_primary_leaf_is_the_seed(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        by_id = {c.id: c.role for c in spec.criteria}
        assert by_id["step_text"] == "seed"
        assert by_id["step_taxon"] == "filter"
        assert by_id["step_expr"] == "filter"


class TestTheReconstructionClaimsNothingItCannotKnow:
    def test_reconstruction_asserts_no_provenance(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        assert all(not c.defaulted() for c in spec.criteria)
        assert all(c.confidence == 0.0 for c in spec.criteria)
        assert all(not c.open_params for c in spec.criteria)
        assert spec.open_slots == []
        assert spec.dropped == []

    def test_the_text_is_the_display_name(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        criterion = next(c for c in spec.criteria if c.id == "step_taxon")
        assert criterion.text == "Plasmodium genes"

    def test_a_node_without_a_display_name_is_labelled_by_its_search(self) -> None:
        root = StrategyStepNode(id="step_a", search_name="GenesByTaxon")
        ast = StrategyAst(record_type="transcript", root=root)

        spec = spec_from_ast(ast, goal="g", listed={})

        assert spec.criteria[0].text == "GenesByTaxon step"

    def test_the_record_type_and_goal_come_through(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="find kinases", listed=_LISTED)

        assert spec.record_type == "transcript"
        assert spec.goal == "find kinases"
        assert spec.title == "kinase hunt"

    def test_each_criterion_takes_the_class_its_search_is_listed_under(self) -> None:
        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed=_LISTED)

        assert {c.id: c.record_class for c in spec.criteria} == {
            "step_text": "transcript",
            "step_taxon": "transcript",
            "step_expr": "transcript",
        }

    def test_a_search_the_catalog_does_not_list_has_no_class(self) -> None:
        unlisted = {k: v for k, v in _LISTED.items() if k != "GenesByTaxon"}

        spec = spec_from_ast(_three_leaf_ast(), goal="g", listed=unlisted)

        assert {c.id: c.record_class for c in spec.criteria} == {
            "step_text": "transcript",
            "step_taxon": None,
            "step_expr": "transcript",
        }

    def test_a_single_leaf_strategy_reconstructs_as_a_seed(self) -> None:
        ast = StrategyAst(
            record_type="transcript",
            root=StrategyStepNode(id="step_only", search_name="GenesByTaxon"),
        )

        spec = spec_from_ast(ast, goal="g", listed={})

        assert [c.role for c in spec.criteria] == ["seed"]
        assert spec.structure is not None
        assert spec.structure.root.kind == "leaf"


class TestTheSheetDecidesWhichParamsTheSpecStates:
    def test_a_parameter_the_site_sets_is_not_stated(self) -> None:
        root = StrategyStepNode(
            id="step_7c2e770b",
            search_name="GenesByRNASeqpfal3D7_Su_seven_stages_rnaSeq_RSRC",
            parameters={
                "profileset_generic": StringValue(value="Pfal3D7 Su seven stages"),
                "dataset_url": StringValue(
                    value="https://qa.plasmodb.org/a/app/record/dataset/DS_66f9e70b8a"
                ),
            },
        )
        ast = StrategyAst(record_type="transcript", root=root)

        spec = site_set_params_dropped(
            spec_from_ast(ast, goal="g", listed={}),
            sheet_params={
                "GenesByRNASeqpfal3D7_Su_seven_stages_rnaSeq_RSRC": visible_sheet(
                    ["profileset_generic"]
                )
            },
        )

        criterion = spec.criteria[0]
        assert "dataset_url" not in criterion.resolved_params
        assert criterion.param_values["profileset_generic"] == StringValue(
            value="Pfal3D7 Su seven stages"
        )

    def test_a_criterion_whose_search_has_no_sheet_is_refused(self) -> None:
        hydrated = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        with pytest.raises(ValueError, match="no sheet was read for GenesByTaxon"):
            site_set_params_dropped(
                hydrated,
                sheet_params={"GenesByText": [], "GenesByRNASeqEvidence": []},
            )

    def test_the_hydrated_spec_is_left_alone(self) -> None:
        hydrated = spec_from_ast(_three_leaf_ast(), goal="g", listed={})

        site_set_params_dropped(hydrated, sheet_params={name: [] for name in _LISTED})

        criterion = next(c for c in hydrated.criteria if c.id == "step_taxon")
        assert "organism" in criterion.resolved_params


def test_a_value_read_from_the_strategy_is_held_not_stated() -> None:
    """The strategy holds the value; who set it is not on record."""
    ast = StrategyAst(record_type="transcript", root=_text_leaf())

    [criterion] = spec_from_ast(ast, goal="g", listed={}).criteria

    assert criterion.resolved_params == {
        "text_expression": BoundValue(
            value=StringValue(value="protease"), source="held"
        )
    }
