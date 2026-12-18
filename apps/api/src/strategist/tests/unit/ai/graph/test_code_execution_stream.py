"""Unit tests for provider CodeExecutionTool stream translation and arg unwrapping."""

from __future__ import annotations

import base64
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic_ai.messages import (
    BinaryImage,
    FilePart,
    NativeToolCallPart,
    NativeToolReturnPart,
    PartDeltaEvent,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    ToolCallPartDelta,
)

from strategist.ai.graph import _code_execution_stream
from strategist.ai.graph._code_execution_stream import (
    CodeExecutionStreamTranslator,
    normalize_code_args,
)
from strategist.platform.sandbox_files import download_anthropic_images


async def test_stream_translator_normalizes_openai_code_logs_and_plot_image() -> None:
    emitted: list[dict[str, Any]] = []
    translator = CodeExecutionStreamTranslator(model_id="openai:gpt-6-luna")
    call_id = "ci_1"
    png_bytes = b"\x89PNG\r\n\x1a\nplot"

    consumed_start = await translator.intercept(
        PartStartEvent(
            index=0,
            part=NativeToolCallPart(
                tool_name="code_execution",
                tool_call_id=call_id,
                args={"code": "# Rank fold changes\nprint(42)"},
            ),
        ),
        emitted.append,
    )
    consumed_return = await translator.intercept(
        PartStartEvent(
            index=1,
            part=NativeToolReturnPart(
                tool_name="code_execution",
                tool_call_id=call_id,
                content={"status": "completed", "logs": ["42"]},
            ),
        ),
        emitted.append,
    )
    consumed_image = await translator.intercept(
        PartStartEvent(
            index=2,
            part=FilePart(
                id=call_id,
                content=BinaryImage(data=png_bytes, media_type="image/png"),
            ),
        ),
        emitted.append,
    )
    consumed_text = await translator.intercept(
        PartStartEvent(index=3, part=TextPart(content="Done.")),
        emitted.append,
    )

    assert (consumed_start, consumed_return, consumed_image, consumed_text) == (
        True,
        True,
        True,
        False,
    )
    final_chunk = emitted[-1]["chunk"]
    assert final_chunk["type"] == "data-code-execution"
    assert final_chunk["id"] == call_id
    assert final_chunk["data"] == {
        "id": call_id,
        "status": "completed",
        "title": "Rank fold changes",
        "language": "python",
        "code": "# Rank fold changes\nprint(42)",
        "stdout": "42",
        "stderr": "",
        "images": [
            {
                "dataUrl": f"data:image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}",
                "mediaType": "image/png",
                "alt": "Generated figure",
            }
        ],
    }


async def test_stream_translator_unwraps_anthropic_bash_and_downloads_images(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    emitted: list[dict[str, Any]] = []
    call_id = "srvtoolu_1"
    png_bytes = b"\x89PNG\r\n\x1a\nfig"

    class _FakeResponse:
        async def read(self) -> bytes:
            return png_bytes

    class _FakeFiles:
        async def retrieve_metadata(self, file_id: str) -> object:
            assert file_id == "file_out_1"
            return SimpleNamespace(
                id=file_id,
                mime_type="image/png",
                size_bytes=len(png_bytes),
                filename="volcano.png",
            )

        async def download(self, file_id: str) -> _FakeResponse:
            assert file_id == "file_out_1"
            return _FakeResponse()

    fake_provider = SimpleNamespace(
        client=SimpleNamespace(beta=SimpleNamespace(files=_FakeFiles()))
    )
    monkeypatch.setattr(
        "strategist.platform.sandbox_files.keyed_provider",
        lambda _model_id: (fake_provider, "deployment"),
    )
    monkeypatch.setattr(
        _code_execution_stream,
        "download_anthropic_images",
        download_anthropic_images,
    )

    translator = CodeExecutionStreamTranslator(model_id="anthropic:claude-sonnet-5-5")
    await translator.intercept(
        PartStartEvent(
            index=0,
            part=NativeToolCallPart(
                tool_name="bash_code_execution",
                tool_call_id=call_id,
                args="",
            ),
        ),
        emitted.append,
    )
    await translator.intercept(
        PartDeltaEvent(
            index=0,
            delta=ToolCallPartDelta(
                tool_call_id=call_id,
                args_delta='{"command": "python3 - <<\'EOF\'\\n# Top hits\\nprint(7)\\nEOF"}',
            ),
        ),
        emitted.append,
    )
    await translator.intercept(
        PartEndEvent(
            index=0,
            part=NativeToolCallPart(
                tool_name="bash_code_execution",
                tool_call_id=call_id,
                args={"command": "python3 - <<'EOF'\n# Top hits\nprint(7)\nEOF"},
            ),
        ),
        emitted.append,
    )
    await translator.intercept(
        PartStartEvent(
            index=1,
            part=NativeToolReturnPart(
                tool_name="bash_code_execution",
                tool_call_id=call_id,
                content={
                    "type": "bash_code_execution_result",
                    "stdout": "7\n",
                    "stderr": "",
                    "return_code": 0,
                    "content": [
                        {"type": "bash_code_execution_output", "file_id": "file_out_1"}
                    ],
                },
            ),
        ),
        emitted.append,
    )

    final_data = emitted[-1]["chunk"]["data"]
    assert final_data["title"] == "Top hits"
    assert final_data["language"] == "python"
    assert final_data["code"] == "# Top hits\nprint(7)"
    assert final_data["stdout"] == "7\n"
    assert final_data["returnCode"] == 0
    assert final_data["images"] == [
        {
            "dataUrl": f"data:image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}",
            "mediaType": "image/png",
            "alt": "volcano.png",
        }
    ]


async def test_stream_translator_marks_google_outcome_error() -> None:
    emitted: list[dict[str, Any]] = []
    translator = CodeExecutionStreamTranslator(model_id="google:gemini-3.8-flash")
    await translator.intercept(
        PartStartEvent(
            index=0,
            part=NativeToolCallPart(
                tool_name="code_execution",
                tool_call_id="gc_1",
                args={"language": "PYTHON", "code": "1 / 0"},
            ),
        ),
        emitted.append,
    )
    await translator.intercept(
        PartStartEvent(
            index=1,
            part=NativeToolReturnPart(
                tool_name="code_execution",
                tool_call_id="gc_1",
                content={"outcome": "OUTCOME_FAILED", "output": "ZeroDivisionError"},
            ),
        ),
        emitted.append,
    )
    assert emitted[-1]["chunk"]["data"]["status"] == "error"
    assert emitted[-1]["chunk"]["data"]["stdout"] == "ZeroDivisionError"


def test_normalize_code_args_unwraps_anthropic_compound_bash_python() -> None:
    heredoc_cmd = (
        "mkdir -p /tmp/pf3d7 && cd /tmp/pf3d7 && python3 << 'PYEOF'\n"
        "# Compare stage log2FC\n"
        "print(42)\n"
        "PYEOF"
    )
    code, lang, title = normalize_code_args(
        {"command": heredoc_cmd}, tool_name="bash_code_execution"
    )
    assert lang == "python"
    assert title == "Compare stage log2FC"
    assert code == "# Compare stage log2FC\nprint(42)"

    script_cmd = (
        "cat > /tmp/run.py << 'EOF'\n"
        "# Spearman rank test\n"
        "print('ok')\n"
        "EOF\n"
        "python3 /tmp/run.py"
    )
    code2, lang2, title2 = normalize_code_args(
        {"command": script_cmd}, tool_name="bash_code_execution"
    )
    assert lang2 == "python"
    assert title2 == "Spearman rank test"
    assert code2 == "# Spearman rank test\nprint('ok')"
