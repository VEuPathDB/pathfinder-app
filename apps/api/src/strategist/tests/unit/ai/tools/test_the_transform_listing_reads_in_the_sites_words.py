import pytest

from strategist.ai.tools.standalone import catalog
from strategist.ai.tools.standalone.catalog import list_transforms

from .conftest import agent_run_context, summary_of


async def test_the_transform_listing_says_what_it_read_on_which_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _none(_site_id: str) -> list[object]:
        return []

    monkeypatch.setattr(catalog, "site_transform_listings", _none)

    returned = await list_transforms(agent_run_context(site_id="toxodb"))

    said = summary_of(returned).data
    assert (said["action"], said["result"]) == (
        "Read the transform searches on ToxoDB",
        "0 transform searches",
    )
