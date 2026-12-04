from __future__ import annotations

from typing import Annotated

from pydantic import BeforeValidator
from veupathdb.wdk import shown_name_of


def _shown(display_name: str) -> str:
    return shown_name_of(display_name, "")


ShownName = Annotated[str, BeforeValidator(_shown)]
