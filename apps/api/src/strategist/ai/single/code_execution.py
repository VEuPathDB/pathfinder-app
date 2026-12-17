"""Provider capability gating, settings, and data-file mounting for CodeExecutionTool."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from pydantic_ai import BinaryContent, UploadedFile
from pydantic_ai.messages import UserContent
from pydantic_ai.settings import ModelSettings

from strategist.ai.conversation.attachments import (
    DATA_MEDIA_TYPES,
    INLINE_DATA_FILE_MAX_BYTES,
)
from strategist.platform.sandbox_files import (
    delete_sandbox_files,
    upload_sandbox_file,
)

_SUPPORTED_PREFIXES = ("openai:", "anthropic:", "google:")
_FILE_UPLOAD_PREFIXES = ("openai:", "anthropic:")
_PREVIEW_LINES = 10
_GEMINI_INLINE_CHAR_CAP = 60_000

CODE_EXECUTION_INSTRUCTIONS = (
    "## Python analysis\n"
    "You have a Python code-execution sandbox for statistics, ranking, custom comparisons, "
    "uploaded table analysis, and figures. Keep VEuPathDB search and strategy work on the "
    "site tools, add short ``#`` comments on non-obvious cutoffs or weights, and print "
    "sample sizes and missing-value counts clearly in stdout."
)


def supports_code_execution(model_id: str) -> bool:
    """True when ``model_id`` runs on a provider with server-side CodeExecutionTool."""
    return model_id.startswith(_SUPPORTED_PREFIXES)


def supports_sandbox_file_uploads(model_id: str) -> bool:
    """True when the provider accepts uploaded files via CodeExecutionTool.files."""
    return model_id.startswith(_FILE_UPLOAD_PREFIXES)


def with_code_execution_settings(
    model_id: str,
    settings: ModelSettings,
    *,
    enabled: bool,
) -> ModelSettings:
    """Enable OpenAI Responses code-interpreter logs and generated images when active."""
    if not (enabled and model_id.startswith("openai:")):
        return settings
    merged: dict[str, object] = dict(settings)
    merged["openai_include_code_execution_outputs"] = True
    return cast("ModelSettings", merged)


def _fence_language(filename: str, media_type: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".json" or media_type == "application/json":
        return "json"
    if ext in {".tsv", ".csv"} or media_type in {
        "text/csv",
        "text/tab-separated-values",
    }:
        return "csv"
    return "text"


def _head_lines(text: str, count: int) -> str:
    lines = text.splitlines()
    head = "\n".join(lines[:count])
    if len(lines) > count:
        return f"{head}\n... ({len(lines) - count} more lines)"
    return head


def _inline_text_block(filename: str, media_type: str, data: bytes) -> str:
    text = data.decode("utf-8", errors="replace")
    lang = _fence_language(filename, media_type)
    return (
        f"Attached data file `{filename}` ({len(data)} bytes):\n```{lang}\n{text}\n```"
    )


def _gemini_preview_block(filename: str, data: bytes) -> str:
    text = data.decode("utf-8", errors="replace")
    clipped = text[:_GEMINI_INLINE_CHAR_CAP]
    return (
        f"Attached data file `{filename}` ({len(data)} bytes) exceeds Gemini's inline "
        "limit and cannot be mounted directly into Gemini's Python sandbox. Only a prefix "
        "preview is shown below; let the researcher know if full-file analysis needs an "
        "OpenAI or Anthropic model.\n"
        f"```text\n{clipped}\n```"
    )


def _mounted_note(filename: str, data: bytes, identifier: str) -> str:
    preview = _head_lines(data.decode("utf-8", errors="replace"), _PREVIEW_LINES)
    return (
        f"Mounted data file `{identifier}` ({len(data)} bytes) in the Python sandbox. "
        f"Preview:\n```text\n{preview}\n```"
    )


def _is_data_binary(item: UserContent) -> bool:
    return isinstance(item, BinaryContent) and item.media_type in DATA_MEDIA_TYPES


@asynccontextmanager
async def prepare_sandbox_files(
    prompt: str | Sequence[UserContent] | None,
    *,
    model_id: str,
    enabled: bool,
) -> AsyncIterator[tuple[str | Sequence[UserContent] | None, list[UploadedFile]]]:
    """Rewrite tabular attachments into inline text or mounted sandbox files."""
    if not enabled or prompt is None or isinstance(prompt, str):
        yield prompt, []
        return
    if not any(_is_data_binary(item) for item in prompt):
        yield prompt, []
        return

    uploaded: list[UploadedFile] = []
    rewritten: list[UserContent] = []
    can_upload = supports_sandbox_file_uploads(model_id)
    try:
        for index, item in enumerate(prompt):
            if (
                not isinstance(item, BinaryContent)
                or item.media_type not in DATA_MEDIA_TYPES
            ):
                rewritten.append(item)
                continue
            filename = item.identifier or f"data_{index + 1}.csv"
            if len(item.data) <= INLINE_DATA_FILE_MAX_BYTES:
                rewritten.append(
                    _inline_text_block(filename, item.media_type, item.data)
                )
                continue
            if can_upload:
                mounted = await upload_sandbox_file(
                    model_id,
                    filename=filename,
                    data=item.data,
                    media_type=item.media_type,
                )
                if mounted is not None:
                    uploaded.append(mounted)
                    rewritten.append(
                        _mounted_note(
                            filename, item.data, mounted.identifier or filename
                        )
                    )
                    continue
            rewritten.append(_gemini_preview_block(filename, item.data))
        yield rewritten, uploaded
    finally:
        await delete_sandbox_files(model_id, uploaded)


__all__ = [
    "CODE_EXECUTION_INSTRUCTIONS",
    "prepare_sandbox_files",
    "supports_code_execution",
    "supports_sandbox_file_uploads",
    "with_code_execution_settings",
]
