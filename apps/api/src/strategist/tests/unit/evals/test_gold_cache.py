"""Unit tests for build-keyed gold gene-set storage."""

from __future__ import annotations

import datetime
from pathlib import Path

from strategist.evals.geneset import GoldGeneSet
from strategist.evals.gold_cache import GoldCache, GoldCacheEntry


def test_gold_cache_round_trips_by_site_and_build(tmp_path: Path) -> None:
    cache = GoldCache(tmp_path)
    reading = GoldGeneSet(
        case_name="uat-s2-plasmodb",
        reading_index=0,
        site_id="plasmodb",
        host="muharram.plasmodb.org",
        build="72",
        measured_on=datetime.date(2026, 12, 9),
        record_type="transcript",
        gene_ids=["PF3D7_0100100", "PF3D7_0100200"],
    )
    entry = GoldCacheEntry(
        case_name="uat-s2-plasmodb",
        site_id="plasmodb",
        host="muharram.plasmodb.org",
        build="72",
        measured_on=datetime.date(2026, 12, 9),
        readings=[reading],
    )
    saved = cache.save(entry)
    assert saved == tmp_path / "plasmodb" / "72" / "uat-s2-plasmodb.json"
    assert cache.load("uat-s2-plasmodb", "plasmodb", "72") == [reading]
    assert cache.load("uat-s2-plasmodb", "plasmodb", "73") == []
    assert cache.entries() == [entry]


def test_gold_cache_sanitizes_build_for_path(tmp_path: Path) -> None:
    cache = GoldCache(tmp_path)
    path = cache.path_for("case-a", "orthomcl", "8.2/rc 1")
    assert path == tmp_path / "orthomcl" / "8.2_rc_1" / "case-a.json"
