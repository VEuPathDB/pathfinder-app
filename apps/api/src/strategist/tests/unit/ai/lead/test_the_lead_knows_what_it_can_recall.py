"""The Lead's briefing names how many memories of each kind it can recall, or
notes when memory is turned off."""

from __future__ import annotations

import dataclasses

from strategist.ai.lead.lead_pins import pinned_memory_index
from strategist.tests._support.recording_memory_store import RecordingMemoryStore
from strategist.tests._support.run_context import lead_run_context


def test_memory_off_tells_lead_not_to_call_memory_tools() -> None:
    ctx = lead_run_context()

    pinned = pinned_memory_index(ctx)

    assert pinned is not None
    assert "turned off" in pinned
    assert "Settings > Memory" in pinned


def test_no_memory_to_recall_pins_nothing() -> None:
    ctx = lead_run_context()
    ctx.deps.runtime = dataclasses.replace(
        ctx.deps.runtime, memory_store=RecordingMemoryStore()
    )

    assert [pinned_memory_index(ctx)] == [None]


def test_the_index_names_each_kind_and_how_to_recall_it() -> None:
    ctx = lead_run_context()
    ctx.deps.runtime = dataclasses.replace(
        ctx.deps.runtime, memory_store=RecordingMemoryStore()
    )
    ctx.deps.state.domain.memory_index = {"strategy": 12, "case": 3}

    assert pinned_memory_index(ctx) == "\n".join(
        [
            "## What you can recall about this user",
            (
                "Memories from earlier conversations on this site, not read yet: "
                "12 strategy, 3 case. Call search_memory(query, kind) before guessing "
                "searches or asking to read past conversations when prior work or context "
                "applies."
            ),
        ]
    )
