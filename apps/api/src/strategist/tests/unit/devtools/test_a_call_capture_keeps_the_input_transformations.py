"""The debugger's capture of one model call keeps the input transformations the
provider reports for it."""

from __future__ import annotations

import json
from itertools import count
from pathlib import Path

from assistant_core.models.capture import CapturingModel
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

_TRANSFORMATIONS = [{"type": "reasoning_dropped", "items": 2}]


def _answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    del messages, info
    return ModelResponse(
        parts=[TextPart("Three kinases.")],
        provider_details={"input_transformations": _TRANSFORMATIONS},
    )


async def test_the_response_file_keeps_the_input_transformations(
    tmp_path: Path,
) -> None:
    model = CapturingModel(
        FunctionModel(_answer), run_dir=tmp_path, role="explore", seq=count(1)
    )

    await Agent(model).run("Which kinases?")

    [written] = sorted((tmp_path / "llm").glob("*-response.json"))
    details = json.loads(written.read_text())["response"]["provider_details"]
    assert details["input_transformations"] == _TRANSFORMATIONS
