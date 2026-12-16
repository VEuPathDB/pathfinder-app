import pytest
from veupathdb.domain.parameters import SinglePickValue, StringValue, VocabOption
from veupathdb.domain.strategy import (
    COMBINE_SEARCH_NAME,
    CombineOp,
    StrategyAst,
    StrategyStepNode,
)
from veupathdb.eda import EdaAnalysisDetail
from veupathdb_mcp.catalog import ParameterInfo

from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.domain.strategy.shown_parameters import ShownParameter
from strategist.domain.strategy.step_words import StampedKind, StepWords
from strategist.services.conversations.responses import derive_steps_from_strategy_ast
from strategist.services.eda.export import eda_step_request
from strategist.tests._support.eda_wire import fixture

_WDK_DEFAULT = "boolean_question_TranscriptRecordClasses_TranscriptRecordClass"


@pytest.mark.parametrize(
    ("search_name", "display_name"),
    [(COMBINE_SEARCH_NAME, None), (_WDK_DEFAULT, _WDK_DEFAULT)],
)
def test_an_unnamed_combine_shows_what_it_keeps_and_no_search(
    search_name: str, display_name: str | None
) -> None:
    combine = StrategyStepNode.model_validate(
        {
            "searchName": search_name,
            "displayName": display_name,
            "primaryInput": {"searchName": "GenesByText"},
            "secondaryInput": {"searchName": "GenesByTaxon"},
            "operator": CombineOp.MINUS,
        }
    )
    ast = StrategyAst(record_type="transcript", root=combine)

    resp = derive_steps_from_strategy_ast(ast)[0]

    assert (resp.search_name, resp.display_name) == (
        None,
        "In the first, not the second",
    )


def test_search_step_keeps_search_name_as_display_name() -> None:
    leaf = StrategyStepNode(search_name="GenesByText")
    ast = StrategyAst(record_type="transcript", root=leaf)

    resp = derive_steps_from_strategy_ast(ast)[0]

    assert resp.display_name == "GenesByText"


def test_shown_parameters_hides_internal_params_and_uses_display_labels() -> None:
    leaf = StrategyStepNode(
        search_name="GenesByGeneList",
        parameters={
            "organism": SinglePickValue(value="Plasmodium falciparum 3D7"),
            "gene_list_dataset": SinglePickValue(
                value="pfal3D7_subcellular_localization_Haldar_RSRC"
            ),
            "site_secret": StringValue(value="internal"),
            "hidden_internal": StringValue(value="secret"),
        },
    )
    ast = StrategyAst(record_type="transcript", root=leaf)
    sheets = {
        "GenesByGeneList": [
            ParameterInfo(
                name="organism",
                display_name="Organism",
                type="single-pick-vocabulary",
                required=True,
                help="",
                is_visible=True,
                site_set=False,
                is_read_only=False,
            ),
            ParameterInfo(
                name="gene_list_dataset",
                display_name="Gene list dataset",
                type="single-pick-vocabulary",
                required=True,
                help="",
                is_visible=True,
                site_set=False,
                is_read_only=False,
                allowed_values=[
                    VocabOption(
                        value="pfal3D7_subcellular_localization_Haldar_RSRC",
                        display="RBC membrane HT motif",
                    ),
                ],
            ),
            ParameterInfo(
                name="site_secret",
                display_name="Site Secret",
                type="string",
                required=False,
                help="",
                is_visible=True,
                site_set=True,
                is_read_only=True,
            ),
            ParameterInfo(
                name="hidden_internal",
                display_name="Hidden Internal",
                type="string",
                required=False,
                help="",
                is_visible=False,
                site_set=False,
                is_read_only=False,
            ),
        ]
    }

    resp = derive_steps_from_strategy_ast(ast, sheets=sheets)[0]

    assert resp.shown_parameters == [
        ShownParameter(name="Organism", value="Plasmodium falciparum 3D7"),
        ShownParameter(name="Gene list dataset", value="RBC membrane HT motif"),
    ]


def test_exported_analysis_step_shows_rationale_instead_of_internal_eda_params() -> (
    None
):
    detail = EdaAnalysisDetail.model_validate(fixture("analysis_detail_pass_and_de"))
    request = eda_step_request(
        detail,
        dataset_id="DS_e973eadd57",
        effect_size_threshold=1.0,
        significance_threshold=0.05,
    )
    leaf = StrategyStepNode(
        id="step_de",
        search_name="GenesByEdaVizWithCompute",
        parameters={
            name: StringValue(value=value)
            for name, value in request.wdk_parameters().items()
        },
    )
    stamped = StampedKind(
        search_name="GenesByEdaVizWithCompute", kind=AnalysisKind.COMPUTE
    )
    ast = StrategyAst(
        record_type="transcript",
        root=leaf,
        metadata=StepWords(analysis_kinds={leaf.id: stamped}).model_dump(by_alias=True),
    )

    resp = derive_steps_from_strategy_ast(ast)[0]

    assert resp.shown_parameters is not None
    assert len(resp.shown_parameters) == 1
    assert resp.shown_parameters[0].name == "Analysis"
    assert "DESeq" in resp.shown_parameters[0].value
    assert "eda_dataset_id" not in str(resp.shown_parameters)
    assert "studyId" not in str(resp.shown_parameters)
