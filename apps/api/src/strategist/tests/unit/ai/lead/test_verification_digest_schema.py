"""The check's gaps and caveats are the runtime's: VERIFY's output schema does not
offer them, and the wire the researcher's panel reads carries them."""

from __future__ import annotations

from strategist.ai.graph.state import VerificationDigest


def test_the_wire_carries_the_gaps_and_the_caveats() -> None:
    wire = VerificationDigest.model_json_schema(mode="serialization", by_alias=True)

    assert {"caveats", "gaps"} <= set(wire["properties"])
