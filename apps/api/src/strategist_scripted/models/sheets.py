"""What FRAME's instructions pin, read back: the parameter sheets it copies a
value from, and the criteria its workspace holds bound."""

from __future__ import annotations

import re

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field, TypeAdapter


class PinnedOption(CamelModel):
    model_config = ConfigDict(extra="ignore")

    value: str


class PinnedEntry(CamelModel):
    """The fields of a pinned sheet entry the mock reads; the pin leaves out a
    field that holds no value."""

    model_config = ConfigDict(extra="ignore")

    name: str
    organism_param: bool = False
    vocabulary: list[PinnedOption] = Field(default_factory=list)


_ENTRIES = TypeAdapter(list[PinnedEntry])
_WORKSPACE_HEAD = "# FRAME workspace (in-progress spec)"
_WORKSPACE_END = "structure_set="
_HELD = re.compile(r"^- \[(?P<cid>[^\]]+)\]")
_STRAIN_WORDS = 3
# The name parts that pair a reference parameter with its comparison.
_REFERENCE = "_ref_"
_COMPARISON = "_comp_"


def sheet_entries(instructions: str, criterion_id: str) -> list[PinnedEntry]:
    """The entries of the sheet pinned for one criterion, or none."""
    lines = instructions.splitlines()
    head = f"### sheet for {criterion_id} -> "
    start = next((i for i, line in enumerate(lines) if line.startswith(head)), None)
    if start is None:
        return []
    for line in lines[start + 1 :]:
        if line.startswith("###"):
            return []
        if line.startswith("["):
            return _ENTRIES.validate_json(line)
    return []
