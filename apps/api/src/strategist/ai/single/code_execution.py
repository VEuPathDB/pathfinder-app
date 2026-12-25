"""Provider capability gating, settings, and data-file mounting for CodeExecutionTool."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from pydantic_ai import BinaryContent, UploadedFile
from pydantic_ai.messages import UserContent
from pydantic_ai.settings import ModelSettings
from pydantic_ai.ui.vercel_ai.request_types import FileUIPart, TextUIPart

from strategist.ai.conversation.attachments import (
    DATA_MEDIA_TYPES,
    INLINE_DATA_FILE_MAX_BYTES,
)
from strategist.platform.model_keys import is_mock_deployment
from strategist.platform.sandbox_files import (
    delete_sandbox_files,
    upload_sandbox_file,
)

_SUPPORTED_PREFIXES = ("openai:", "anthropic:", "google:")
_FILE_UPLOAD_PREFIXES = ("openai:", "anthropic:")
_PREVIEW_LINES = 10
_GEMINI_INLINE_CHAR_CAP = 60_000

MAX_STAGED_FILE_BYTES = 20 * 1024 * 1024
MAX_STAGED_TURN_BYTES = 50 * 1024 * 1024
MAX_STAGED_FILES_PER_TURN = 12
MAX_STAGED_ROWS = 250_000
MAX_STAGED_COLUMNS = 100
MAX_SANDBOX_OUTPUT_CHARS = 10_000

_BASE_INSTRUCTIONS = (
    "## Python analysis\n"
    "You have a Python code-execution sandbox for statistics, ranking, custom comparisons, "
    "uploaded table analysis, and figures. On OpenAI and Anthropic, pass "
    "``to_sandbox=True`` to ``read_records`` (with a step ID, standalone ``request``, or "
    "``draft_handle``) to stage tables (up to 100 explicit columns) for pandas instead of "
    "reading previews inline. After ranking or filtering IDs in Python, call "
    "``commit_gene_list`` to save the cohort as a native strategy step. "
    "Non-image sandbox files (``.txt``, ``.csv``, ``.tsv``, gene-set files) are not "
    "downloadable by the researcher: never save files to ``/mnt/data`` to offer a download "
    "or emit ``sandbox:`` links in your reply. Instead use ``commit_gene_list`` to save a "
    "gene set as a strategy step, ``export_result`` to export a strategy step as CSV/TSV, "
    "or put short formatted lists inline in a fenced code block. "
    "Keep VEuPathDB search and strategy work on the site tools, start every script with "
    "a short ``# <title>`` comment on line 1, add short ``#`` comments on non-obvious "
    "cutoffs or weights, and print aggregates, ``head(20)``, sample sizes, and "
    "missing-value counts clearly in stdout (never dump raw full DataFrames).\n"
)


def truncate_head_tail(text: str, limit: int = MAX_SANDBOX_OUTPUT_CHARS) -> str:
    """Truncate long sandbox stdout/stderr preserving head and tail context."""
    if len(text) <= limit:
        return text
    head_len = int(limit * 0.6)
    tail_len = limit - head_len
    dropped = len(text) - limit
    marker = f"\n... [{dropped:,} chars truncated; print aggregates or head(20)] ...\n"
    return f"{text[:head_len]}{marker}{text[-tail_len:]}"


_ANTHROPIC_FIGURE_INSTRUCTIONS = (
    "For matplotlib figures, save a PNG in the current working directory (not ``/tmp``; "
    "e.g. ``fig.savefig('figure.png', dpi=150, bbox_inches='tight')``) AND call "
    "``plt.show()`` before closing so the figure renders inline. Never emit ``sandbox:`` "
    "links, Markdown image tags, or raw ``<svg>`` markup in your Markdown reply."
)

_DEFAULT_FIGURE_INSTRUCTIONS = (
    "For matplotlib figures, display the plot directly with ``plt.show()`` (do not save a "
    "file to ``/mnt/data`` or print a file path) so the figure renders inline cleanly. "
    "Never emit ``sandbox:`` links, Markdown image tags, or raw ``<svg>`` markup in your "
    "Markdown reply; the figure already renders inline with a download button."
)


def code_execution_instructions(model_id: str = "") -> str:
    """Return provider-tuned Python sandbox instructions for the active model."""
    tail = (
        _ANTHROPIC_FIGURE_INSTRUCTIONS
        if model_id.startswith("anthropic:")
        else _DEFAULT_FIGURE_INSTRUCTIONS
    )
    return f"{_BASE_INSTRUCTIONS}{tail}"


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


def _mounted_note(filename: str, data: bytes, mounted: UploadedFile) -> str:
    identifier = mounted.identifier or filename
    if mounted.provider_name == "openai":
        location = (
            f"at `/mnt/data/{mounted.file_id}-{identifier}` "
            f"(or `glob.glob('/mnt/data/*{identifier}')`)"
        )
    else:
        location = (
            f"in the sandbox container (file ID `{mounted.file_id}`; "
            f"check `./{identifier}` or locate `*{identifier}` under `/files` or `/mnt`)"
        )
    preview = _head_lines(data.decode("utf-8", errors="replace"), _PREVIEW_LINES)
    return (
        f"Mounted data file `{identifier}` ({len(data)} bytes) {location}.\n"
        f"Preview:\n```text\n{preview}\n```"
    )


def _is_data_binary(item: UserContent) -> bool:
    return isinstance(item, BinaryContent) and item.media_type in DATA_MEDIA_TYPES


def _next_filename(
    file_parts: Sequence[FileUIPart],
    file_cursor: list[int],
    item: BinaryContent,
    data_index: int,
) -> str:
    idx = file_cursor[0]
    file_cursor[0] += 1
    if idx < len(file_parts) and file_parts[idx].filename:
        return file_parts[idx].filename or f"data_{data_index}.csv"
    return item.identifier or f"data_{data_index}.csv"


async def _rewrite_data_item(
    item: BinaryContent,
    *,
    filename: str,
    model_id: str,
    can_upload: bool,
    uploaded: list[UploadedFile],
) -> UserContent:
    if can_upload:
        mounted = await upload_sandbox_file(
            model_id,
            filename=filename,
            data=item.data,
            media_type=item.media_type,
        )
        if mounted is not None:
            uploaded.append(mounted)
            return _mounted_note(filename, item.data, mounted)
    if len(item.data) <= INLINE_DATA_FILE_MAX_BYTES:
        return _inline_text_block(filename, item.media_type, item.data)
    return _gemini_preview_block(filename, item.data)


@asynccontextmanager
async def prepare_sandbox_files(
    prompt: str | Sequence[UserContent] | None,
    *,
    model_id: str,
    enabled: bool,
    user_parts: Sequence[TextUIPart | FileUIPart] = (),
) -> AsyncIterator[tuple[str | Sequence[UserContent] | None, list[UploadedFile]]]:
    """Rewrite tabular attachments into mounted sandbox files or inline text."""
    if not enabled or prompt is None or isinstance(prompt, str):
        yield prompt, []
        return
    if not any(_is_data_binary(item) for item in prompt):
        yield prompt, []
        return

    uploaded: list[UploadedFile] = []
    rewritten: list[UserContent] = []
    file_parts = [part for part in user_parts if isinstance(part, FileUIPart)]
    file_cursor = [0]
    can_upload = supports_sandbox_file_uploads(model_id) and not is_mock_deployment()
    try:
        for index, item in enumerate(prompt):
            if not isinstance(item, BinaryContent):
                rewritten.append(item)
                continue
            filename = _next_filename(file_parts, file_cursor, item, index + 1)
            if item.media_type not in DATA_MEDIA_TYPES:
                rewritten.append(item)
                continue
            rewritten.append(
                await _rewrite_data_item(
                    item,
                    filename=filename,
                    model_id=model_id,
                    can_upload=can_upload,
                    uploaded=uploaded,
                )
            )
        yield rewritten, uploaded
    finally:
        await delete_sandbox_files(model_id, uploaded)


__all__ = [
    "MAX_SANDBOX_OUTPUT_CHARS",
    "MAX_STAGED_COLUMNS",
    "MAX_STAGED_FILES_PER_TURN",
    "MAX_STAGED_FILE_BYTES",
    "MAX_STAGED_ROWS",
    "MAX_STAGED_TURN_BYTES",
    "code_execution_instructions",
    "prepare_sandbox_files",
    "supports_code_execution",
    "supports_sandbox_file_uploads",
    "truncate_head_tail",
    "with_code_execution_settings",
]
