"""A compose file of the repository read as plain YAML."""

from __future__ import annotations

from typing import Any

import yaml

from strategist.platform.paths import REPO_ROOT

_MERGE_TAGS = (" !override", " !reset")


def compose_file(relative: str) -> dict[str, Any]:
    """The file's mapping, with the merge tags compose reads left out."""
    text = (REPO_ROOT / relative).read_text()
    for tag in _MERGE_TAGS:
        text = text.replace(tag, "")
    loaded: dict[str, Any] = yaml.safe_load(text)
    return loaded
