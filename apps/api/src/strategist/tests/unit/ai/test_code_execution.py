"""Unit tests for provider-side CodeExecutionTool gating, settings, files, and stream normalization."""

from __future__ import annotations

import base64
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai import BinaryContent, UploadedFile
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
from pydantic_ai.ui.vercel_ai.request_types import FileUIPart

from strategist.ai.conversation.attachments import (
    INLINE_DATA_FILE_MAX_BYTES,
    read_attachments,
)
from strategist.ai.graph import _code_execution_stream
from strategist.ai.graph._code_execution_stream import CodeExecutionStreamTranslator
from strategist.ai.single import code_execution
from strategist.ai.single.code_execution import (
    prepare_sandbox_files,
    supports_code_execution,
    supports_sandbox_file_uploads,
    with_code_execution_settings,
)
from strategist.platform.attachment_errors import AttachmentNotReadableError
from strategist.platform.model_catalog import get_model_entry
from strategist.platform.sandbox_files import download_anthropic_images


def test_provider_support_flags() -> None:
    assert supports_code_execution("openai:gpt-6-luna") is True
    assert supports_code_execution("anthropic:claude-haiku-5-5") is True
    assert supports_code_execution("google:gemini-3.8-flash") is True
    assert supports_code_execution("ollama:llama3") is False
    assert supports_code_execution("mock:deterministic") is False

    assert supports_sandbox_file_uploads("openai:gpt-6.1-terra") is True
    assert supports_sandbox_file_uploads("anthropic:claude-sonnet-5-5") is True
    assert supports_sandbox_file_uploads("google:gemini-3.8-flash") is False


def test_with_code_execution_settings_enables_openai_outputs_only_for_openai() -> None:
    openai_settings = with_code_execution_settings(
        "openai:gpt-6-luna", {"temperature": 0.2}, enabled=True
    )
    assert openai_settings == {
        "temperature": 0.2,
        "openai_include_code_execution_outputs": True,
    }
    assert with_code_execution_settings(
        "openai:gpt-6-luna", {"temperature": 0.2}, enabled=False
    ) == {"temperature": 0.2}
    assert with_code_execution_settings(
        "anthropic:claude-sonnet-5-5", {"max_tokens": 100}, enabled=True
    ) == {"max_tokens": 100}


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


def test_read_attachments_allows_tabular_files_only_when_code_execution_enabled() -> (
    None
):
    model = get_model_entry("google:gemini-3.8-flash")
    assert model is not None
    csv_raw = base64.b64encode(b"gene_id,log2fc\nPF3D7_0100100,2.4\n").decode("ascii")
    part = FileUIPart(
        media_type="text/csv",
        filename="de.csv",
        url=f"data:text/csv;base64,{csv_raw}",
    )

    accepted = read_attachments([part], model, code_execution_enabled=True)
    assert accepted[0].filename == "de.csv"
    assert accepted[0].media_type == "text/csv"

    with pytest.raises(AttachmentNotReadableError):
        read_attachments([part], model, code_execution_enabled=False)


async def test_prepare_sandbox_files_inlines_small_and_uploads_large_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    small_csv = BinaryContent(
        data=b"gene_id,score\nG1,0.9\n",
        media_type="text/csv",
        identifier="small.csv",
    )
    async with prepare_sandbox_files(
        ["Analyze this", small_csv],
        model_id="google:gemini-3.8-flash",
        enabled=True,
    ) as (prompt_items, uploaded):
        assert uploaded == []
        assert isinstance(prompt_items, list)
        assert isinstance(prompt_items[1], str)
        assert "Attached data file `small.csv`" in prompt_items[1]
        assert "G1,0.9" in prompt_items[1]

    large_bytes = b"gene_id,val\n" + (b"PF3D7_0100100,1.25\n" * 8000)
    assert len(large_bytes) > INLINE_DATA_FILE_MAX_BYTES
    large_csv = BinaryContent(
        data=large_bytes,
        media_type="text/csv",
        identifier="big.csv",
    )
    deleted: list[str] = []

    async def _fake_upload(
        model_id: str, *, filename: str, data: bytes, media_type: str
    ) -> Any:
        del model_id, data
        return UploadedFile(
            file_id=f"file-{uuid4().hex[:6]}",
            provider_name="openai",
            media_type=media_type,
            identifier=filename,
        )

    async def _fake_delete(model_id: str, items: Any) -> list[str]:
        del model_id
        deleted.extend(item.file_id for item in items)
        return []

    monkeypatch.setattr(code_execution, "upload_sandbox_file", _fake_upload)
    monkeypatch.setattr(code_execution, "delete_sandbox_files", _fake_delete)

    uploaded_id = ""
    async with prepare_sandbox_files(
        [large_csv],
        model_id="openai:gpt-6.1-terra",
        enabled=True,
    ) as (prompt_items, uploaded):
        assert len(uploaded) == 1
        uploaded_id = uploaded[0].file_id
        assert isinstance(prompt_items, list)
        assert isinstance(prompt_items[0], str)
        assert "Mounted data file `big.csv`" in prompt_items[0]

    assert deleted == [uploaded_id]

    async with prepare_sandbox_files(
        [large_csv],
        model_id="google:gemini-3.8-flash",
        enabled=True,
    ) as (gemini_items, gemini_uploaded):
        assert gemini_uploaded == []
        assert isinstance(gemini_items, list)
        assert isinstance(gemini_items[0], str)
        assert "exceeds Gemini's inline limit" in gemini_items[0]
