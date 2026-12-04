"""A sample of N reads one gene at each of N offsets spread over the step, in one
report when the step holds at most ten records per sampled gene and otherwise in
one window of each quarter, so a gene family whose ids sort together fills one
offset and not the sample."""

from __future__ import annotations

from pydantic_ai import Tool

from strategist.ai.tools.standalone import _sample_page, step_ids
from strategist.ai.tools.standalone._result_models import MAX_SAMPLE_LIMIT

_GENE_TOTAL = 840


def test_the_offsets_fall_one_in_each_stride() -> None:
    offsets = _sample_page.spread_offsets(_GENE_TOTAL, 8, seed="m:42")

    assert [o // 105 for o in offsets] == list(range(8))


def test_a_step_smaller_than_the_sample_is_read_whole() -> None:
    assert _sample_page.spread_offsets(3, 8, seed="m:42") == [0, 1, 2]


def test_a_hundred_records_sampled_at_eight_give_eight_offsets_across_the_step() -> (
    None
):
    offsets = _sample_page.spread_offsets(100, 8, seed="m:42")

    assert len(set(offsets)) == 8
    assert [i * 100 // 8 <= o < (i + 1) * 100 // 8 for i, o in enumerate(offsets)] == [
        True
    ] * 8


def test_an_empty_step_has_no_offset() -> None:
    assert _sample_page.spread_offsets(0, 8, seed="m:42") == []


def test_a_limited_id_read_takes_no_more_ids_than_a_sample() -> None:
    """A limited read takes its ids from one report, as the sample does."""
    schema = Tool(step_ids.read_step_ids).tool_def.parameters_json_schema

    [limited, _] = schema["properties"]["limit"]["anyOf"]

    assert (limited["minimum"], limited["maximum"]) == (1, MAX_SAMPLE_LIMIT)
