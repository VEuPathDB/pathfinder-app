from __future__ import annotations

import pytest

from strategist.services.strategies.sheet_params import catalog_search_definition
from strategist.tests._support.organism_reads import TRANSCRIPT
from strategist.tests._support.record_classes import list_every_search_under

_UNRECORDED = "GenesByNoSuchSearch"


async def test_a_search_no_test_lists_fails_the_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_every_search_under(monkeypatch, TRANSCRIPT.url_segment)

    with pytest.raises(pytest.fail.Exception, match=_UNRECORDED):
        await catalog_search_definition("plasmodb", TRANSCRIPT.url_segment, _UNRECORDED)


@pytest.mark.unrecorded_searches(_UNRECORDED)
async def test_a_search_the_test_lists_is_served_bare(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    list_every_search_under(monkeypatch, TRANSCRIPT.url_segment)

    served = await catalog_search_definition(
        "plasmodb", TRANSCRIPT.url_segment, _UNRECORDED
    )

    assert served.url_segment == _UNRECORDED
