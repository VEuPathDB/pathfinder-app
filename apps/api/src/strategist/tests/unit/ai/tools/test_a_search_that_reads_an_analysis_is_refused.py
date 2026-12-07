from __future__ import annotations

import json
from pathlib import Path

import pytest
from veupathdb.errors import WDKError
from veupathdb.wdk import WDKSearch
from veupathdb_mcp.catalog import COMPUTE_QUERY, ParameterInfo

from strategist.ai.tools.standalone.search_reads import count_search
from strategist.ai.tools.standalone.variant_comparison import compare_search_variants
from strategist.domain.refusal import Check
from strategist.platform.refusals import ProblemsRefusal
from strategist.services.eda import analysis_kinds
from strategist.services.experiment import variant_comparison
from strategist.services.experiment.variant_comparison import VariantInput
from strategist.tests._support.explore_turns import RecordedReports
from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.qa_recording import qa_recording
from strategist.tests._support.record_classes import list_searches_under
from strategist.tests._support.recorded_searches import (
    serve_stated_reads,
    serve_variant_judgement,
)
from strategist.tests._support.run_context import lead_run_context

_FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "wdk"
_DESEQ = "GenesByRNASeqpfal3D7_Su_seven_stages_rnaSeq_RSRCDESeq"
_PARSEABLE = '{"studyId":"DS_66f9e70b8a","displayName":"x"}'
_BUILD_REFUSAL = (
    f"{_DESEQ} reads a study analysis document, and Strategist writes that "
    "document from the conversation's open analysis. Place the analysis's genes "
    "in the strategy with create_eda_step, or recut an export the strategy holds "
    "with create_eda_step placement replace."
)


def _deseq() -> WDKSearch:
    raw = json.loads(
        qa_recording(_FIXTURES / "user_dataset_searches_plasmodb.json").read_text()
    )
    compute = next(e for e in raw if e["urlSegment"] == COMPUTE_QUERY)
    return WDKSearch.model_validate(
        {**compute, "urlSegment": _DESEQ, "fullName": f"GeneQuestions.{_DESEQ}"}
    )


_SEARCH = _deseq()


async def _sheet(
    site_id: str, record_type: str, search_name: str, context: dict[str, str]
) -> list[ParameterInfo]:
    del site_id, record_type, search_name, context
    return sheet_of(list(_SEARCH.parameters or []))


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> RecordedReports:
    monkeypatch.setattr(variant_comparison, "search_parameters", _sheet)
    serve_stated_reads(monkeypatch, [_SEARCH])
    serve_variant_judgement(monkeypatch, [_SEARCH])
    list_searches_under(monkeypatch, "transcript", [_DESEQ])
    reports = RecordedReports(answers={})
    monkeypatch.setattr(variant_comparison, "get_wdk_client", lambda _site: reports)
    return reports


def _stated(label: str) -> VariantInput:
    return VariantInput.model_validate(
        {
            "label": label,
            "searchName": _DESEQ,
            "parameters": {
                "eda_dataset_id": "DS_66f9e70b8a",
                "eda_analysis_spec": _PARSEABLE,
            },
        }
    )


async def test_count_search_refuses_a_parseable_analysis_document(
    served: RecordedReports,
) -> None:
    with pytest.raises(ProblemsRefusal) as refused:
        await count_search(lead_run_context(), _stated("seven stages"))

    [problem] = refused.value.problems.found
    assert (problem.key.check, problem.key.search) == (
        Check.UNBUILT_EDA_CRITERION,
        _DESEQ,
    )
    assert problem.sentence == _BUILD_REFUSAL
    assert served.ran == []


async def test_compare_search_variants_refuses_it_before_any_report(
    served: RecordedReports,
) -> None:
    with pytest.raises(ProblemsRefusal) as refused:
        await compare_search_variants(
            lead_run_context(), [_stated("first"), _stated("second")]
        )

    assert [p.sentence for p in refused.value.problems.found] == [_BUILD_REFUSAL]
    assert served.ran == []


async def test_a_definition_that_does_not_read_counts_nothing(
    served: RecordedReports, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _unread(site_id: str, record_type: str, search_name: str) -> WDKSearch:
        del site_id, record_type, search_name
        unavailable = "Service Unavailable"
        raise WDKError(unavailable, status=503)

    monkeypatch.setattr(analysis_kinds, "read_search_definition", _unread)

    with pytest.raises(WDKError):
        await count_search(lead_run_context(), _stated("seven stages"))

    assert served.ran == []
