"""Unit tests for provider-side CodeExecutionTool gating, settings, files, and stream normalization."""

from __future__ import annotations

import base64
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai import BinaryContent, UploadedFile
from pydantic_ai.ui.vercel_ai.request_types import FileUIPart, TextUIPart

from strategist.ai.conversation.attachments import (
    INLINE_DATA_FILE_MAX_BYTES,
    read_attachments,
)
from strategist.ai.single import code_execution
from strategist.ai.single.code_execution import (
    code_execution_instructions,
    prepare_sandbox_files,
    supports_code_execution,
    supports_sandbox_file_uploads,
    with_code_execution_settings,
)
from strategist.platform.attachment_errors import AttachmentNotReadableError
from strategist.platform.model_catalog import get_model_entry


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

    with pytest.raises(AttachmentNotReadableError) as disabled_err:
        read_attachments([part], model, code_execution_enabled=False)
    assert "Settings" in str(disabled_err.value)


def test_code_execution_instructions_cover_plots_titles_and_no_sandbox_links() -> None:
    openai_text = code_execution_instructions("openai:gpt-6-luna")
    assert "plt.show()" in openai_text
    assert "/mnt/data" in openai_text
    assert "do not save a file" in openai_text
    assert "sandbox:" in openai_text
    assert "Markdown image tags" in openai_text
    assert "<svg>" in openai_text
    assert "# " in openai_text

    anthropic_text = code_execution_instructions("anthropic:claude-haiku-5-5")
    assert "plt.show()" in anthropic_text
    assert "current working directory" in anthropic_text
    assert "not ``/tmp``" in anthropic_text
    assert "savefig" in anthropic_text
    assert "sandbox:" in anthropic_text
    assert "<svg>" in anthropic_text


def test_code_execution_instructions_forbid_non_image_sandbox_downloads() -> None:
    for model_id in ("openai:gpt-6-luna", "anthropic:claude-haiku-5-5"):
        text = code_execution_instructions(model_id)
        assert ".txt" in text
        assert ".csv" in text
        assert ".tsv" in text
        assert "not downloadable" in text
        assert "commit_gene_list" in text
        assert "export_result" in text
        assert "fenced code block" in text
        assert "sandbox:" in text


async def test_prepare_sandbox_files_inlines_small_and_uploads_large_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    small_csv = BinaryContent(
        data=b"gene_id,score\nG1,0.9\n",
        media_type="text/csv",
        identifier="3a4ee1",
    )
    user_parts: list[TextUIPart | FileUIPart] = [
        TextUIPart(text="Analyze this"),
        FileUIPart(
            media_type="text/csv",
            filename="small_real.csv",
            url="data:text/csv;base64,Z2VuZV9pZCxzY29yZQpHMSwwLjkK",
        ),
    ]
    async with prepare_sandbox_files(
        ["Analyze this", small_csv],
        model_id="google:gemini-3.8-flash",
        enabled=True,
        user_parts=user_parts,
    ) as (prompt_items, uploaded):
        assert uploaded == []
        assert isinstance(prompt_items, list)
        assert isinstance(prompt_items[1], str)
        assert "Attached data file `small_real.csv`" in prompt_items[1]
        assert "3a4ee1" not in prompt_items[1]
        assert "G1,0.9" in prompt_items[1]

    large_bytes = b"gene_id,val\n" + (b"PF3D7_0100100,1.25\n" * 8000)
    assert len(large_bytes) > INLINE_DATA_FILE_MAX_BYTES
    large_csv = BinaryContent(
        data=large_bytes,
        media_type="text/csv",
        identifier="deadbeef",
    )
    deleted: list[str] = []
    uploaded_names: list[str] = []

    async def _fake_upload(
        model_id: str, *, filename: str, data: bytes, media_type: str
    ) -> Any:
        del model_id, data
        uploaded_names.append(filename)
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
    monkeypatch.setattr(code_execution, "is_mock_deployment", lambda: False)

    # OpenAI mounts even small CSVs when upload is supported, keeping original filename.
    async with prepare_sandbox_files(
        ["Analyze this", small_csv],
        model_id="openai:gpt-6-luna",
        enabled=True,
        user_parts=user_parts,
    ) as (openai_small_items, openai_small_uploaded):
        assert len(openai_small_uploaded) == 1
        assert uploaded_names[-1] == "small_real.csv"
        assert isinstance(openai_small_items, list)
        assert isinstance(openai_small_items[1], str)
        assert (
            f"/mnt/data/{openai_small_uploaded[0].file_id}-small_real.csv"
            in openai_small_items[1]
        )

    uploaded_id = ""
    async with prepare_sandbox_files(
        [large_csv],
        model_id="openai:gpt-6.1-terra",
        enabled=True,
        user_parts=[
            FileUIPart(
                media_type="text/csv",
                filename="big.csv",
                url="data:text/csv;base64,QQ==",
            )
        ],
    ) as (prompt_items, uploaded):
        assert len(uploaded) == 1
        uploaded_id = uploaded[0].file_id
        assert isinstance(prompt_items, list)
        assert isinstance(prompt_items[0], str)
        assert f"/mnt/data/{uploaded_id}-big.csv" in prompt_items[0]

    assert deleted[-1] == uploaded_id

    async with prepare_sandbox_files(
        [large_csv],
        model_id="google:gemini-3.8-flash",
        enabled=True,
        user_parts=[
            FileUIPart(
                media_type="text/csv",
                filename="big.csv",
                url="data:text/csv;base64,QQ==",
            )
        ],
    ) as (gemini_items, gemini_uploaded):
        assert gemini_uploaded == []
        assert isinstance(gemini_items, list)
        assert isinstance(gemini_items[0], str)
        assert "Mounted" not in gemini_items[0]
        assert "big.csv" in gemini_items[0]
        assert "exceeds Gemini's inline limit" in gemini_items[0]
