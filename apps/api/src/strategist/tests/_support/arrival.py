from __future__ import annotations

import pytest

from strategist.ai.graph import arrival


async def _no_change(*_args: object) -> None:
    return None


def serve_no_last_change(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(arrival, "read_the_last_change", _no_change)
