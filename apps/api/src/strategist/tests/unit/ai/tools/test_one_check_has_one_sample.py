"""An identical sample call answers the same records while the step's answer is
the same, in this message or a later one, so a re-read of them is the repeat the
record-read budget refuses by name and a later turn can show the sample again."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from veupathdb.wdk import WDKAnswer, WDKFilterValue, WDKSortSpec

from strategist.ai.tools.standalone import _sample_page, results

_STEP_TOTAL = 1101


class _Step:
    """A step of 1,101 genes whose record at offset n is gene n."""

    def __init__(self) -> None:
        self.read: list[int] = []

    async def get_step_records(
        self,
        step_id: int,
        attributes: list[str] | None = None,
        tables: list[str] | None = None,
        pagination: dict[str, int] | None = None,
        sorting: list[WDKSortSpec] | None = None,
        *,
        view_filters: Sequence[WDKFilterValue] | None = None,
    ) -> WDKAnswer:
        del attributes, tables, sorting, view_filters
        self.read.append(step_id)
        page = pagination or {}
        offset, wanted = page.get("offset", 0), page.get("numRecords", 0)
        return WDKAnswer.model_validate(
            {
                "meta": {"displayTotalCount": _STEP_TOTAL, "attributes": []},
                "records": [
                    {
                        "displayName": f"ACA1_{gene:06d}",
                        "id": [{"name": "source_id", "value": f"ACA1_{gene:06d}"}],
                        "attributes": {},
                    }
                    for gene in range(offset, offset + wanted)
                ],
            }
        )


@pytest.fixture(autouse=True)
def served(monkeypatch: pytest.MonkeyPatch) -> _Step:
    async def _none(*_: object, own_search: str | None) -> list[str]:
        del own_search
        return []

    step = _Step()
    monkeypatch.setattr(_sample_page, "get_strategy_api", lambda site_id: step)
    return step


def test_the_offsets_are_drawn_from_the_seed_one_in_each_stride() -> None:
    seed = results.sample_seed(441126163, "")
    offsets = _sample_page.spread_offsets(_STEP_TOTAL, 8, seed=seed)

    assert offsets == _sample_page.spread_offsets(_STEP_TOTAL, 8, seed=seed)
    assert [o * 8 // _STEP_TOTAL for o in offsets] == list(range(8))


def test_another_step_or_another_answer_draws_its_own_offsets() -> None:
    held = _sample_page.spread_offsets(
        _STEP_TOTAL, 8, seed=results.sample_seed(441126163, "a1")
    )
    other_step = _sample_page.spread_offsets(
        _STEP_TOTAL, 8, seed=results.sample_seed(441126164, "a1")
    )
    other_answer = _sample_page.spread_offsets(
        _STEP_TOTAL, 8, seed=results.sample_seed(441126163, "a2")
    )

    assert (other_step != held, other_answer != held) == (True, True)
