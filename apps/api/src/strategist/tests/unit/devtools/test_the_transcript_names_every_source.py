"""The transcript shows each record the facts part read under its step."""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

from assistant_core.platform.types import JSONObject

from strategist.devtools.capture import RunCapture
from strategist.domain.record_facts import SourceFact
from strategist.domain.turn_facts import StepFact, TurnFacts


def _new(tmp_path: Path) -> RunCapture:
    return RunCapture(
        conversation_id=uuid4(), turn_id=uuid4(), run_dir=tmp_path, quiet=True
    )


def _write(capture: RunCapture, chunk: JSONObject) -> None:
    asyncio.run(capture.write(chunk))


def _facts_section(transcript: str) -> str:
    return transcript.split("## Facts\n\n", 1)[1].split("\n\n## ", 1)[0]


_EBI = "https://qa.hostdb.org/hostdb.qa/app/record/gene/EBI_26400"


def test_a_record_read_from_a_step_shows_under_that_step(tmp_path: Path) -> None:
    capture = _new(tmp_path)
    facts = TurnFacts(
        steps=[StepFact(step_id="step_af8c56ad", display_name="Text", count=9)],
        sources=[
            SourceFact(
                url=_EBI,
                record_id="EBI_26400",
                step_id="step_af8c56ad",
                step_name="Text",
            ),
            SourceFact(url=_EBI, record_id="EBI_26400", step_id="step_gone"),
        ],
        root_count=9,
    )
    _write(
        capture,
        {"type": "data-facts", "data": facts.model_dump(by_alias=True, mode="json")},
    )

    transcript = (capture.flush() / "transcript.md").read_text()

    assert _facts_section(transcript).splitlines() == [
        "Strategy",
        "Text: 9 genes",
        f"  Read from Text: EBI_26400: {_EBI}",
        "Result: 9 genes",
        f"not shown, its step is not in the facts: Read: EBI_26400: {_EBI}",
    ]
