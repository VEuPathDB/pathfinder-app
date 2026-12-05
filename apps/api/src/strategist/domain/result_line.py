from __future__ import annotations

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
