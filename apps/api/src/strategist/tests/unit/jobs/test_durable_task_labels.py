"""Per-task labels derived from durable tool arguments."""

from __future__ import annotations

from typing import Any

import pytest
from assistant_core.tasks.declaration import declared_durable_tools, task_label

from strategist.jobs.impls import register_all_tools


def _stored(kwargs: dict[str, Any]) -> dict[str, Any]:
    return {"args": [], "kwargs": kwargs}


def test_every_non_host_durable_tool_registers_a_label_builder() -> None:
    register_all_tools()
    missing = [
        tool.tool_name
        for tool in declared_durable_tools()
        if not tool.host_started and tool.label_from_args is None
    ]
    assert missing == []


@pytest.mark.parametrize(
    ("tool_name", "kwargs", "expected"),
    [
        (
            "run_eda_compute",
            {
                "group_a_labels": ["Egg"],
                "group_b_labels": ["Miracidia"],
                "caption": "Egg vs Miracidia",
            },
            "Differential expression: Egg vs Miracidia",
        ),
        (
            "run_eda_compute",
            {
                "group_a_labels": ["A1", "A2"],
                "group_b_labels": ["B1", "B2", "B3"],
            },
            "Differential expression: A1, A2 vs B1 (+2 more)",
        ),
        (
            "run_eda_compute",
            {"caption": "Infected vs uninfected"},
            "Differential expression: Infected vs uninfected",
        ),
        ("run_eda_compute", {}, None),
        (
            "run_eda_dimensionality_reduction",
            {"caption": "Samples separated by developmental stage"},
            "PCA: Samples separated by developmental stage",
        ),
        ("run_eda_dimensionality_reduction", {}, None),
        (
            "run_enrichment",
            {
                "step_name": "Signal peptide candidates",
                "analyses": [
                    "go_process",
                    "go_function",
                    "go_component",
                    "pathway",
                    "word",
                ],
                "organism": "Plasmodium falciparum 3D7",
            },
            "Enrichment: Signal peptide candidates (Plasmodium falciparum 3D7)",
        ),
        (
            "run_enrichment",
            {
                "step_name": "Signal peptide candidates",
                "analyses": ["go_process", "pathway"],
                "organism": None,
            },
            "Enrichment (GO process, Pathway): Signal peptide candidates",
        ),
        ("run_enrichment", {}, None),
        (
            "run_control_tests_on_step",
            {"step_name": "Signal peptide", "control_set_name": "Known secreted"},
            "Run control tests: Signal peptide (Known secreted)",
        ),
        (
            "run_control_tests_on_step",
            {"control_set_name": "Known secreted"},
            "Run control tests: Known secreted",
        ),
        ("run_control_tests_on_step", {}, None),
        (
            "optimize_search_parameters",
            {
                "step_name": "TMHMM search",
                "parameters": ["min_tm", "max_tm"],
            },
            "Optimize parameters: TMHMM search (min_tm, max_tm)",
        ),
        (
            "optimize_search_parameters",
            {"step_name": "TMHMM search", "parameters": None},
            "Optimize parameters: TMHMM search",
        ),
        ("optimize_search_parameters", {}, None),
        (
            "separate_controls",
            {
                "positive_controls": ["g1", "g2", "g3"],
                "negative_controls": ["n1"],
                "mode": "exact",
            },
            "Separate controls: 3 positives vs 1 negatives (exact)",
        ),
        ("separate_controls", {}, None),
    ],
)
def test_durable_tool_labels_from_stored_args(
    tool_name: str, kwargs: dict[str, Any], expected: str | None
) -> None:
    register_all_tools()
    assert task_label(tool_name, _stored(kwargs)) == expected
