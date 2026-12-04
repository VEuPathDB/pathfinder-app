from __future__ import annotations

import string
from typing import Annotated

from pydantic import BeforeValidator

_NAME_END = string.whitespace + ":"


def _shown(display_name: str) -> str:
    return display_name.rstrip(_NAME_END)


type ShownName = Annotated[str, BeforeValidator(_shown)]
