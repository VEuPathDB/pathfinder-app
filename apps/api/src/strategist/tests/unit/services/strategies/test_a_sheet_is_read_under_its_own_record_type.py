from __future__ import annotations

import pytest
from veupathdb.domain.parameters import StringValue
from veupathdb.domain.strategy import StrategyAst, StrategyStepNode
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import EDA_ANALYSIS_SPEC_PARAM, EDA_DATASET_ID_PARAM

from strategist.ai.lead.pre_turn import stated_spec_of
from strategist.domain.strategy.analysis_binding import AnalysisKind
from strategist.domain.strategy.step_words import StampedKind
from strategist.domain.unread import Unread
from strategist.services.eda import analysis_kinds
from strategist.services.eda.analysis_kinds import analysis_kinds_of
from strategist.services.strategies import sheet_params
from strategist.services.strategies.sheet_params import (
    read_sheets,
    sheet_params_for_searches,
    unread_sheets,
)
from strategist.tests._support.eda_step_doubles import DE_DATASET
from strategist.tests._support.orthomcl_site import OrthoSite
from strategist.tests.unit.ai.lead._analysis_thread import document


def _serve(monkeypatch: pytest.MonkeyPatch) -> OrthoSite:
    site = OrthoSite()

    async def _definition(_site: str, record_type: str, name: str) -> WDKSearch:
        return site.read(record_type, name)

    monkeypatch.setattr(sheet_params, "read_search_definition", _definition)
    monkeypatch.setattr(analysis_kinds, "read_search_definition", _definition)
    return site


async def test_a_protein_search_of_a_group_strategy_has_its_sheet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = _serve(monkeypatch)

    sheets = await sheet_params_for_searches(
        site_id="orthomcl",
        search_names=["ByIdList", "GroupsFromSequences", "GroupsByPhyleticPattern"],
    )

    assert site.reads == [("sequence", "ByIdList"), ("group", "GroupsFromSequences")]
    assert {
        name: [i.name for i in infos] for name, infos in read_sheets(sheets).items()
    } == {"ByIdList": ["source_ids"], "GroupsFromSequences": []}
    assert unread_sheets(sheets) == {
        "GroupsByPhyleticPattern": Unread(
            reason="the site lists the search under no record type"
        )
    }


async def test_a_protein_step_of_a_group_strategy_has_its_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = _serve(monkeypatch)
    node = StrategyStepNode(
        id="step_protein",
        search_name="ByIdList",
        parameters={
            EDA_DATASET_ID_PARAM: StringValue(value=DE_DATASET),
            EDA_ANALYSIS_SPEC_PARAM: document("18h", 0.05),
        },
    )

    kinds = await analysis_kinds_of(site_id="orthomcl", nodes=[node])

    assert site.reads == [("sequence", "ByIdList")]
    assert kinds == {
        "step_protein": StampedKind(search_name="ByIdList", kind=AnalysisKind.NONE)
    }


async def test_a_group_step_of_a_strategy_recorded_as_genes_reads_the_group_sheet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = _serve(monkeypatch)
    ast = StrategyAst(
        record_type="transcript",
        root=StrategyStepNode(id="step_groups", search_name="GroupsFromSequences"),
    )

    await stated_spec_of(ast, site_id="orthomcl", goal="the protein's group")

    assert ("group", "GroupsFromSequences") in site.reads
    assert ("transcript", "GroupsFromSequences") not in site.reads
