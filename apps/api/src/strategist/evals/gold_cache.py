"""Build-keyed local storage for materialized gold gene sets."""

from __future__ import annotations

import datetime
import re
from pathlib import Path

from assistant_core.platform.pydantic_base import CamelModel
from pydantic import ConfigDict, Field

from strategist.evals.geneset import GoldGeneSet

_UNSAFE_SEGMENT = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_segment(value: str) -> str:
    return _UNSAFE_SEGMENT.sub("_", value.strip()) or "unknown"


class GoldCacheEntry(CamelModel):
    """All materialized gold gene sets for one case on one site build."""

    model_config = ConfigDict(frozen=True)

    case_name: str = Field(min_length=1)
    site_id: str = Field(min_length=1)
    host: str = Field(min_length=1)
    build: str = Field(min_length=1)
    measured_on: datetime.date
    readings: list[GoldGeneSet] = Field(default_factory=list)


class GoldCache:
    """Directory-backed cache of gold gene sets keyed by (site, build, case)."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def path_for(self, case_name: str, site_id: str, build: str) -> Path:
        return (
            self.root
            / _safe_segment(site_id)
            / _safe_segment(build)
            / f"{case_name}.json"
        )

    def save(self, entry: GoldCacheEntry) -> Path:
        path = self.path_for(entry.case_name, entry.site_id, entry.build)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(entry.model_dump_json(indent=2, by_alias=True) + "\n")
        return path

    def load(self, case_name: str, site_id: str, build: str) -> list[GoldGeneSet]:
        path = self.path_for(case_name, site_id, build)
        if not path.is_file():
            return []
        return GoldCacheEntry.model_validate_json(path.read_text()).readings

    def entries(self) -> list[GoldCacheEntry]:
        if not self.root.is_dir():
            return []
        return [
            GoldCacheEntry.model_validate_json(path.read_text())
            for path in sorted(self.root.glob("*/*/*.json"))
        ]


__all__ = ["GoldCache", "GoldCacheEntry"]
