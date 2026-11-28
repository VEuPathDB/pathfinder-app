"""A bind records whether a value is a placeholder, read from the parameter's sheet."""

from __future__ import annotations

from veupathdb.domain.parameters import StringValue

from strategist.tests._support.param_infos import sheet_of
from strategist.tests._support.recorded_searches import client_search
from strategist.tests._support.sheet_sources import sourced_on_sheet


def _bind(value: str) -> tuple[str, bool]:
    infos = sheet_of(client_search("search_genes_by_location").parameters or [])
    bound = sourced_on_sheet({"sequenceId": StringValue(value=value)}, infos)
    held = bound["sequenceId"]
    return held.source, held.placeholder


def test_the_sites_example_prompt_is_a_placeholder_default() -> None:
    assert _bind("(Example: Pf3D7_04_v3)") == ("default", True)


def test_a_sequence_id_is_no_placeholder() -> None:
    assert _bind("Pf3D7_04_v3") == ("chosen", False)
