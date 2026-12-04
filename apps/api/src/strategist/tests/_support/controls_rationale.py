from __future__ import annotations

from strategist.domain.strategy.step_rationale import ControlsInforms, ControlsRationale


def controls_chosen(
    search_name: str = "GenesByGoTerm",
    informs: ControlsInforms = "recovering",
    basis: str = "GO:0044217 other organism part",
) -> ControlsRationale:
    return ControlsRationale(
        task_id="0c6100d2-0000-4000-8000-000000000001",
        search_name=search_name,
        source="enrichment",
        basis=basis,
        informs=informs,
        recovered=42,
        positives=80,
        admitted=0,
        negatives=40,
        result_size=637,
    )
