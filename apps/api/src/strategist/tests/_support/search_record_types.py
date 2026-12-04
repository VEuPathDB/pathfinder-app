"""A catalog that places every search a test names under the transcript record type."""

from __future__ import annotations

import pytest

from strategist.tests._support.recorded_searches import (
    client_search,
    serve_stated_reads,
)


def serve_transcript_searches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every search under transcript, read by the recorded molecular weight
    definition."""
    serve_stated_reads(monkeypatch, [client_search("search_genes_by_molecular_weight")])
