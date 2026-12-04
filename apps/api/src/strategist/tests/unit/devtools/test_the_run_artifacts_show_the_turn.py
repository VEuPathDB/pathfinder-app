"""The transcript shows the facts part before the reply, and each tool file holds
the whole value the tool returned to the model."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from uuid import uuid4

import pytest
from assistant_core.platform.types import JSONObject

from strategist.devtools.capture import (
    RunCapture,
    collect_worker_llm,
    local_run_root,
    worker_llm_dir,
    worker_run_root,
)

# A study step checked against a 1.5-fold request, as the check returns it.
_CHECKED: JSONObject = {
    "stepId": "step_eda",
    "recordCount": 1249,
    "checks": [
        {
            "label": "fold-change cutoff",
            "requested": "1.5",
            "realized": "2.82843",
            "honored": False,
        }
    ],
}


def _new(tmp_path: Path) -> RunCapture:
    return RunCapture(
        conversation_id=uuid4(), turn_id=uuid4(), run_dir=tmp_path, quiet=True
    )


def _write(capture: RunCapture, chunk: JSONObject) -> None:
    asyncio.run(capture.write(chunk))


def _announced() -> JSONObject:
    return {
        "type": "tool-input-available",
        "toolCallId": "call_check",
        "toolName": "check_study_step",
        "input": {"step_id": "step_eda", "requested_fold_change": 1.5},
    }


def _failed() -> JSONObject:
    return {
        "type": "tool-output-error",
        "toolCallId": "call_check",
        "errorText": "1,249 records at 2.82843-fold",
    }


def _model_request(tmp_path: Path) -> None:
    llm = tmp_path / "llm"
    llm.mkdir(parents=True)
    request = {
        "role": "single",
        "messages": [
            {
                "kind": "request",
                "parts": [
                    {
                        "part_kind": "tool-return",
                        "tool_name": "check_study_step",
                        "tool_call_id": "call_check",
                        "content": _CHECKED,
                    }
                ],
            }
        ],
    }
    (llm / "0001-single-request.json").write_text(json.dumps(request))


def test_a_tool_file_holds_the_whole_value_the_model_read(tmp_path: Path) -> None:
    capture = _new(tmp_path)
    _model_request(tmp_path)
    _write(capture, _announced())
    _write(capture, _failed())

    out = capture.flush()

    written = json.loads((out / "tools" / "01-check_study_step.json").read_text())
    assert written["result"] == "1,249 records at 2.82843-fold"
    assert written["output"] == _CHECKED
    assert written["output"]["checks"][0]["honored"] is False


def test_a_tool_file_with_no_model_request_holds_no_output(tmp_path: Path) -> None:
    capture = _new(tmp_path)
    _write(capture, _announced())
    _write(capture, _failed())

    written = json.loads(
        (capture.flush() / "tools" / "01-check_study_step.json").read_text()
    )

    assert written["result"] == "1,249 records at 2.82843-fold"
    assert written["output"] is None


def test_a_lead_call_holds_the_output_its_event_carried(tmp_path: Path) -> None:
    capture = _new(tmp_path)
    _write(
        capture,
        {
            "type": "tool-input-available",
            "toolCallId": "call_lead",
            "toolName": "check_study_step",
            "input": {"step_id": "step_eda"},
        },
    )
    _write(
        capture,
        {
            "type": "tool-output-available",
            "toolCallId": "call_lead",
            "output": _CHECKED,
        },
    )

    written = json.loads(
        (capture.flush() / "tools" / "01-check_study_step.json").read_text()
    )

    assert written["output"] == _CHECKED


def test_the_worker_writes_its_model_requests_under_the_shared_mount() -> None:
    turn = uuid4()

    assert worker_llm_dir(turn).is_relative_to(worker_run_root())
    assert worker_llm_dir(turn).name == str(turn)


def test_a_worker_with_no_container_mount_writes_under_the_root_the_run_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PF_WORKER_RUN_ROOT", str(tmp_path))
    turn = uuid4()

    assert worker_llm_dir(turn) == tmp_path / ".worker-llm" / str(turn)
    assert local_run_root() == tmp_path


def test_the_default_worker_root_is_the_compose_mount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PF_WORKER_RUN_ROOT", raising=False)

    assert worker_run_root() == Path("/data/pf-runs")


def test_a_worker_turn_s_model_requests_reach_a_run_dir_outside_the_mount(
    tmp_path: Path,
) -> None:
    shared = tmp_path / "pf-runs"
    run_dir = tmp_path / "scratch" / "turn1"
    capture = RunCapture(
        conversation_id=uuid4(), turn_id=uuid4(), run_dir=run_dir, quiet=True
    )
    staged = shared / worker_llm_dir(capture.turn_id).relative_to(worker_run_root())
    _model_request(staged)
    _write(capture, _announced())
    _write(capture, _failed())

    moved = collect_worker_llm(shared, capture.turn_id, run_dir)

    assert moved is True
    assert not staged.exists()
    written = json.loads(
        (capture.flush() / "tools" / "01-check_study_step.json").read_text()
    )
    assert written["output"] == _CHECKED


def test_a_worker_turn_that_wrote_nothing_says_so(tmp_path: Path) -> None:
    assert collect_worker_llm(tmp_path, uuid4(), tmp_path / "run") is False
