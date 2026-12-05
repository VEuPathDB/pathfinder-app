from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

RESULT_LINE_PART: Final = "data-result-line"


class ResultLine(CamelModel):
    model_config = ConfigDict(frozen=True)

    size: str | None
    site_name: str = Field(min_length=1)
    download_url: str = Field(min_length=1)
    url: str = Field(pattern=r"^https?://")


class TurnFile(CamelModel):
    model_config = ConfigDict(frozen=True)

    url: str = Field(min_length=1)
    media_type: str = Field(min_length=1)


def files_beside(line: ResultLine | None, files: Sequence[TurnFile]) -> list[TurnFile]:
    offered = None if line is None else line.download_url
    return [file for file in files if file.url != offered]


__all__ = ["RESULT_LINE_PART", "ResultLine", "TurnFile", "files_beside"]
