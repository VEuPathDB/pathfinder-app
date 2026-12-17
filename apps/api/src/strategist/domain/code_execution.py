"""Normalized payload for provider-executed Python code blocks and figures."""

from __future__ import annotations

from typing import Final, Literal

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict

CODE_EXECUTION_PART: Final = "data-code-execution"

type CodeExecutionStatus = Literal["running", "completed", "error"]


class CodeExecutionImage(CamelModel):
    """One figure produced by a sandboxed Python execution."""

    model_config = ConfigDict(frozen=True)

    data_url: str
    media_type: str
    alt: str = "Generated figure"


class CodeExecutionPart(CamelModel):
    """One code execution run and its outputs, streamed into the conversation."""

    model_config = ConfigDict(frozen=True)

    id: str
    status: CodeExecutionStatus
    title: str = "Python analysis"
    language: str = "python"
    code: str = ""
    stdout: str = ""
    stderr: str = ""
    return_code: int | None = None
    images: tuple[CodeExecutionImage, ...] = ()


__all__ = [
    "CODE_EXECUTION_PART",
    "CodeExecutionImage",
    "CodeExecutionPart",
    "CodeExecutionStatus",
]
