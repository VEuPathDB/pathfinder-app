"""The control tests report the counts the service measured, and the
durable answer carries them as an exhibit."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, DataChunk
from veupathdb.domain.parameters import StringValue
from veupathdb_mcp.tool_payloads import ControlOutcome

from strategist.ai.tools.standalone import control_counts, experiment
from strategist.ai.tools.standalone.control_counts import stated_counts


def _durable_result(**overrides: Any) -> dict[str, Any]:
    """The dict shape the worker answers ``run_control_tests_on_step`` with."""
    outcome = ControlOutcome(
        step_id=440299573,
        search_name="GenesByMolecularWeight",
        parameters={"organism": StringValue(value="Plasmodium falciparum 3D7")},
        estimated_size=132,
        positive_recovered_ids=["PF3D7_1031000", "PF3D7_1222600"],
        positive_missed_ids=["PF3D7_0000001"],
        negative_admitted_ids=[],
        negative_excluded_ids=["TGME49_205250"],
    )
    dumped = stated_counts(
        outcome,
        {
            "target_label": "Genes by Molecular Weight",
            "parameter_labels": {"organism": "Organism"},
        },
    ).model_dump(by_alias=True, exclude_none=True, mode="json")
    dumped.update(overrides)
    return {"status": "success", "result": dumped}


def _data_chunks(chunks: Sequence[BaseChunk]) -> list[DataChunk]:
    """Every chunk the tool emitted, read as the data chunk it is."""
    return [DataChunk.model_validate(chunk) for chunk in chunks]


def _exhibits(chunks: Sequence[BaseChunk]) -> list[DataChunk]:
    return [
        chunk
        for chunk in _data_chunks(chunks)
        if chunk.type == "data-control-test-results"
    ]


def test_the_durable_answer_emits_the_exhibit_beside_the_summary() -> None:
    chunks = experiment._control_test_chunks_from_result(
        _durable_result(),
        UUID("3d221443-0074-47d8-8300-addadd147989"),
        "call_sLwqd6ToSyX9TDfOm62FTIT6",
    )

    kinds = [chunk.type for chunk in _data_chunks(chunks)]
    assert kinds == ["data-control-test-results", "data-tool-summary"]
    exhibit = _exhibits(chunks)[0].data
    assert exhibit["taskId"] == "3d221443-0074-47d8-8300-addadd147989"
    assert exhibit["toolCallId"] == "call_sLwqd6ToSyX9TDfOm62FTIT6"
    assert exhibit["targetStepId"] == 440299573
    assert exhibit["targetLabel"] == "Genes by Molecular Weight"
    assert exhibit["targetEstimatedSize"] == 132
    assert exhibit["targetParameters"] == [
        {"label": "Organism", "value": "Plasmodium falciparum 3D7"}
    ]
    assert exhibit["positive"] == {
        "controlsCount": 3,
        "intersectionCount": 2,
        "recall": 2 / 3,
        "falsePositiveRate": None,
        "hitIds": ["PF3D7_1031000", "PF3D7_1222600"],
        "missedIds": ["PF3D7_0000001"],
    }
    assert exhibit["negative"] == {
        "controlsCount": 1,
        "intersectionCount": 0,
        "recall": None,
        "falsePositiveRate": 0.0,
        "hitIds": [],
        "missedIds": ["TGME49_205250"],
    }


def test_the_exhibit_omits_a_control_set_the_test_did_not_run() -> None:
    answer = _durable_result()
    for key in (
        "negativeAdmittedIds",
        "negativeExcludedIds",
        "negativeIntersection",
        "negativeControlsCount",
        "negativeFalsePositiveRate",
    ):
        answer["result"].pop(key, None)

    chunks = experiment._control_test_chunks_from_result(answer, UUID(int=1), "call_1")

    exhibit = _exhibits(chunks)[0].data
    assert exhibit["negative"] is None
    assert exhibit["positive"]["controlsCount"] == 3


def test_a_failed_durable_answer_emits_nothing() -> None:
    chunks = experiment._control_test_chunks_from_result(
        {"status": "failed", "result": {}}, UUID(int=1), "call_1"
    )

    assert chunks == []


def test_the_exhibit_is_dropped_when_no_call_can_carry_it() -> None:
    chunks = experiment._control_test_chunks_from_result(
        _durable_result(), UUID(int=1), None
    )

    assert chunks == []


def test_the_exhibit_never_shows_a_search_url_segment() -> None:
    answer = _durable_result()
    answer["result"]["targetLabel"] = ""

    chunks = experiment._control_test_chunks_from_result(answer, UUID(int=2), "call_2")

    exhibit = _exhibits(chunks)[0].data
    assert exhibit["targetLabel"] == "step 440299573"


def test_a_parameter_keeps_its_wdk_name_when_the_run_resolved_none() -> None:
    answer = _durable_result()
    answer["result"]["parameterLabels"] = {}

    chunks = experiment._control_test_chunks_from_result(answer, UUID(int=3), "call_3")

    exhibit = _exhibits(chunks)[0].data
    assert exhibit["targetParameters"] == [
        {"label": "organism", "value": "Plasmodium falciparum 3D7"}
    ]


def test_a_long_parameter_value_is_cut_to_a_readable_length() -> None:
    ids = ",".join(f"PF3D7_{index:07d}" for index in range(40))
    answer = _durable_result()
    answer["result"]["parameters"] = {"dsGeneIds": ids}

    chunks = experiment._control_test_chunks_from_result(answer, UUID(int=4), "call_4")

    shown = _exhibits(chunks)[0].data["targetParameters"][0]["value"]
    assert shown == f"{ids[: control_counts.VALUE_CHARS]} (cut from 559 characters)"
