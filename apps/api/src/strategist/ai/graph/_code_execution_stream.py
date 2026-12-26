"""Translate provider-native CodeExecutionTool stream events into data-code-execution chunks."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from assistant_core.graph.emit import emit_chunk
from pydantic import BaseModel, ConfigDict, field_validator
from pydantic_ai.messages import (
    AgentStreamEvent,
    BinaryImage,
    FilePart,
    ModelMessage,
    ModelResponse,
    NativeToolCallPart,
    NativeToolReturnPart,
    PartDeltaEvent,
    PartEndEvent,
    PartStartEvent,
    TextPart,
    ToolCallPartDelta,
)
from pydantic_ai.ui.vercel_ai.response_types import DataChunk

from strategist.ai.single.code_execution import truncate_head_tail
from strategist.domain.code_execution import (
    CODE_EXECUTION_PART,
    CodeExecutionImage,
    CodeExecutionPart,
)
from strategist.platform.sandbox_files import download_anthropic_images

CODE_EXECUTION_TOOL_NAMES = frozenset(
    {"code_execution", "bash_code_execution", "text_editor_code_execution"}
)
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_MAX_IMAGES = 6
_MAX_TITLE_CHARS = 80
_MAX_PINNED_RUN_CHARS = 4_000
_MAX_PINNED_CODE_OUTPUT_CHARS = 8_000
_HEREDOC_RE = re.compile(
    r"python3?(?:\s+-)?\s+<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?\n(?P<body>.*?)\n\1(?:\s|$)",
    re.DOTALL,
)
_SCRIPT_HEREDOC_RE = re.compile(
    r"cat\s+>\s*\S+\.py\s+<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?\n(?P<body>.*?)\n\1(?:\s|$)",
    re.DOTALL,
)
_INLINE_PY_RE = re.compile(r"^python3?\s+-c\s+(['\"])(?P<body>.*)\1\s*$", re.DOTALL)


def _parse_args_dict(raw: str | dict[str, Any] | None) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    stripped = raw.strip()
    if not stripped:
        return {}
    try:
        loaded = json.loads(stripped)
    except ValueError:
        return {"code": raw}
    return loaded if isinstance(loaded, dict) else {"code": raw}


def _unwrap_bash_command(command: str) -> tuple[str, str]:
    stripped = command.strip()
    if match := _HEREDOC_RE.search(stripped):
        return match.group("body").rstrip(), "python"
    if match := _SCRIPT_HEREDOC_RE.search(stripped):
        return match.group("body").rstrip(), "python"
    if match := _INLINE_PY_RE.match(stripped):
        return match.group("body").replace("\\n", "\n"), "python"
    return stripped, "bash"


def _derive_title(code: str) -> str:
    for line in code.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if heading and len(heading) <= _MAX_TITLE_CHARS:
                return heading
        elif stripped:
            break
    return "Python analysis"


def normalize_code_args(
    raw_args: str | dict[str, Any] | None,
    *,
    tool_name: str,
) -> tuple[str, str, str]:
    """Return ``(code, language, title)`` normalized across providers."""
    parsed = _parse_args_dict(raw_args)
    if "code" in parsed and isinstance(parsed["code"], str):
        code = parsed["code"]
        raw_lang = parsed.get("language")
        lang = str(raw_lang).lower() if raw_lang else "python"
        return code, lang, _derive_title(code)
    if "command" in parsed and isinstance(parsed["command"], str):
        code, lang = _unwrap_bash_command(parsed["command"])
        return code, lang, _derive_title(code)
    if tool_name == "text_editor_code_execution" and "file_text" in parsed:
        text = str(parsed["file_text"])
        return text, "python", _derive_title(text)
    fallback = json.dumps(parsed, indent=2) if parsed else ""
    return fallback, "python", "Python analysis"


@dataclass(frozen=True)
class ParsedReturn:
    stdout: str = ""
    stderr: str = ""
    return_code: int | None = None
    is_error: bool = False
    file_ids: tuple[str, ...] = ()


class _GoogleReturnPayload(BaseModel):
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)
    outcome: str = ""
    output: str = ""

    @field_validator("outcome", "output", mode="before")
    @classmethod
    def _coerce_none(cls, value: object) -> str:
        return "" if value is None else str(value)


class _OpenAIReturnPayload(BaseModel):
    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)
    logs: str = ""
    status: str = ""

    @field_validator("logs", mode="before")
    @classmethod
    def _join_logs(cls, value: object) -> str:
        if isinstance(value, list):
            return "\n".join(str(line) for line in value)
        return "" if value is None else str(value)

    @field_validator("status", mode="before")
    @classmethod
    def _coerce_status(cls, value: object) -> str:
        return "" if value is None else str(value)


def parse_code_execution_return(content: Any) -> ParsedReturn:
    """Normalize return payloads from OpenAI, Anthropic, and Google sandboxes."""
    if isinstance(content, str):
        return ParsedReturn(stdout=content)
    if not isinstance(content, dict):
        return ParsedReturn(stdout="" if content is None else str(content))

    if "outcome" in content:
        google = _GoogleReturnPayload.model_validate(content)
        return ParsedReturn(
            stdout=google.output,
            is_error=google.outcome != "OUTCOME_OK",
        )

    if "logs" in content or "status" in content:
        openai = _OpenAIReturnPayload.model_validate(content)
        return ParsedReturn(
            stdout=openai.logs,
            is_error=openai.status in {"failed", "incomplete"},
        )

    block_type = str(content.get("type") or "")
    if block_type.endswith("_error"):
        error_code = str(content.get("error_code") or "execution_error")
        return ParsedReturn(stderr=error_code, return_code=1, is_error=True)

    return _parse_anthropic_result(content)


def _parse_anthropic_result(content: dict[str, Any]) -> ParsedReturn:
    stdout = str(content.get("stdout") or "")
    stderr = str(content.get("stderr") or "")
    raw_code = content.get("return_code")
    return_code = int(raw_code) if isinstance(raw_code, int) else None
    is_error = return_code is not None and return_code != 0
    items = content.get("content")
    file_ids = (
        [
            entry["file_id"]
            for entry in items
            if isinstance(entry, dict) and isinstance(entry.get("file_id"), str)
        ]
        if isinstance(items, list)
        else []
    )
    return ParsedReturn(
        stdout=stdout,
        stderr=stderr,
        return_code=return_code,
        is_error=is_error,
        file_ids=tuple(file_ids),
    )


def _emit_part(writer: Any, part: CodeExecutionPart) -> None:
    chunk = DataChunk(
        type=CODE_EXECUTION_PART,
        id=part.id,
        data=part.model_dump(by_alias=True, exclude_none=True, mode="json"),
    )
    emit_chunk(writer, chunk)


@dataclass
class CodeExecutionStreamTranslator:
    """Consumes native code-execution stream events and writes normalized parts."""

    model_id: str
    _parts: dict[str, CodeExecutionPart] = field(default_factory=dict)
    _call_indices: dict[int, tuple[str, str]] = field(default_factory=dict)
    _args_buffer: dict[int, str] = field(default_factory=dict)
    _file_indices: set[int] = field(default_factory=set)
    _last_call_id: str | None = None

    async def intercept(self, event: AgentStreamEvent, writer: Any) -> bool:
        """Emit normalized ``data-code-execution`` chunks when ``event`` belongs to the sandbox."""
        consumed = True
        match event:
            case PartStartEvent(index=index, part=NativeToolCallPart() as part) if (
                part.tool_name in CODE_EXECUTION_TOOL_NAMES
            ):
                self._on_call_start(index, part, writer)
            case PartDeltaEvent(index=index, delta=ToolCallPartDelta() as delta) if (
                index in self._call_indices
            ):
                self._on_call_delta(index, delta)
            case PartEndEvent(index=index, part=NativeToolCallPart() as part) if (
                index in self._call_indices
            ):
                self._on_call_end(index, part, writer)
            case PartStartEvent(part=NativeToolReturnPart() as part) if (
                part.tool_name in CODE_EXECUTION_TOOL_NAMES
            ):
                await self._on_return(part, writer)
            case PartEndEvent(part=NativeToolReturnPart() as part) if (
                part.tool_name in CODE_EXECUTION_TOOL_NAMES
            ):
                pass
            case PartStartEvent(
                index=index,
                part=FilePart(id=part_id, content=BinaryImage() as image),
            ) if self._owns_image(part_id):
                self._file_indices.add(index)
                self._attach_binary_image(part_id, image, writer)
            case PartEndEvent(index=index, part=FilePart()) if (
                index in self._file_indices
            ):
                self._file_indices.discard(index)
            case PartStartEvent(part=TextPart()):
                self._last_call_id = None
                consumed = False
            case _:
                consumed = False
        return consumed

    def _owns_image(self, part_id: str | None) -> bool:
        if part_id is not None and part_id in self._parts:
            return True
        return self._last_call_id is not None and self._last_call_id in self._parts

    def _on_call_start(self, index: int, part: NativeToolCallPart, writer: Any) -> None:
        call_id = part.tool_call_id
        self._call_indices[index] = (call_id, part.tool_name)
        self._last_call_id = call_id
        if isinstance(part.args, str):
            self._args_buffer[index] = part.args
        code, lang, title = normalize_code_args(part.args, tool_name=part.tool_name)
        record = CodeExecutionPart(
            id=call_id,
            status="running",
            title=title,
            language=lang,
            code=code,
        )
        self._parts[call_id] = record
        _emit_part(writer, record)

    def _on_call_delta(self, index: int, delta: ToolCallPartDelta) -> None:
        if isinstance(delta.args_delta, str):
            self._args_buffer[index] = (
                self._args_buffer.get(index, "") + delta.args_delta
            )

    def _on_call_end(self, index: int, part: NativeToolCallPart, writer: Any) -> None:
        call_id, tool_name = self._call_indices.pop(index)
        buffered = self._args_buffer.pop(index, None)
        raw_args = part.args if part.args is not None else buffered
        code, lang, title = normalize_code_args(raw_args, tool_name=tool_name)
        prior = self._parts.get(call_id)
        updated = (prior or CodeExecutionPart(id=call_id, status="running")).model_copy(
            update={"code": code, "language": lang, "title": title}
        )
        self._parts[call_id] = updated
        _emit_part(writer, updated)

    async def _on_return(self, part: NativeToolReturnPart, writer: Any) -> None:
        call_id = part.tool_call_id
        self._last_call_id = call_id
        parsed = parse_code_execution_return(part.content)
        images = await download_anthropic_images(self.model_id, parsed.file_ids)
        prior = self._parts.get(call_id) or CodeExecutionPart(
            id=call_id, status="running"
        )
        merged_images = (*prior.images, *images)[:_MAX_IMAGES]
        status = (
            "error" if parsed.is_error or part.outcome != "success" else "completed"
        )
        updated = prior.model_copy(
            update={
                "status": status,
                "stdout": truncate_head_tail(parsed.stdout or prior.stdout),
                "stderr": truncate_head_tail(parsed.stderr or prior.stderr),
                "return_code": parsed.return_code,
                "images": merged_images,
            }
        )
        self._parts[call_id] = updated
        _emit_part(writer, updated)

    def _attach_binary_image(
        self, part_id: str | None, image: BinaryImage, writer: Any
    ) -> None:
        target_id = (
            part_id
            if part_id is not None and part_id in self._parts
            else self._last_call_id
        )
        if target_id is None or target_id not in self._parts:
            return
        if len(image.data) > _MAX_IMAGE_BYTES:
            return
        prior = self._parts[target_id]
        if len(prior.images) >= _MAX_IMAGES:
            return
        encoded = base64.b64encode(image.data).decode("ascii")
        next_image = CodeExecutionImage(
            data_url=f"data:{image.media_type};base64,{encoded}",
            media_type=image.media_type,
        )
        updated = prior.model_copy(update={"images": (*prior.images, next_image)})
        self._parts[target_id] = updated
        _emit_part(writer, updated)


def format_turn_code_outputs(
    messages: Sequence[ModelMessage], start: int
) -> str | None:
    """Format non-empty code-execution outputs from the current turn for replay."""
    titles: dict[str, str] = {}
    entries: list[str] = []
    for msg in messages[start:]:
        if not isinstance(msg, ModelResponse):
            continue
        for part in msg.parts:
            if (
                isinstance(part, NativeToolCallPart)
                and part.tool_name in CODE_EXECUTION_TOOL_NAMES
            ):
                raw_args: str | dict[str, Any] | None = (
                    part.args
                    if isinstance(part.args, str)
                    else dict(part.args)
                    if isinstance(part.args, dict)
                    else None
                )
                titles[part.tool_call_id] = normalize_code_args(
                    raw_args, tool_name=part.tool_name
                )[2]
            elif (
                isinstance(part, NativeToolReturnPart)
                and part.tool_name in CODE_EXECUTION_TOOL_NAMES
            ):
                parsed = parse_code_execution_return(part.content)
                stdout = parsed.stdout.strip()
                stderr = parsed.stderr.strip()
                if not stdout and not stderr:
                    continue
                title = titles.get(part.tool_call_id, "Python analysis")
                blocks = [f"### Run {len(entries) + 1}: {title}"]
                if stdout:
                    blocks.append(
                        f"stdout:\n{truncate_head_tail(stdout, _MAX_PINNED_RUN_CHARS)}"
                    )
                if stderr:
                    blocks.append(
                        f"stderr:\n{truncate_head_tail(stderr, _MAX_PINNED_RUN_CHARS)}"
                    )
                entries.append("\n".join(blocks))
    if not entries:
        return None
    body = truncate_head_tail("\n\n".join(entries), _MAX_PINNED_CODE_OUTPUT_CHARS)
    return (
        "## Python sandbox outputs from earlier in this turn\n"
        "Use these recorded outputs directly instead of re-running the same script:\n\n"
        f"{body}"
    )


__all__ = [
    "CODE_EXECUTION_TOOL_NAMES",
    "CodeExecutionStreamTranslator",
    "format_turn_code_outputs",
    "normalize_code_args",
    "parse_code_execution_return",
]
