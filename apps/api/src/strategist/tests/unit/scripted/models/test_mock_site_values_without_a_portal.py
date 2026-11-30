"""A deployment that serves no portal still gives each site its arc values."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from strategist.platform.paths import REPO_ROOT
from strategist.platform.stage_sites import use_sites_file
from strategist_scripted.models import site_values
from strategist_scripted.models.site_values import SiteValues


@pytest.fixture
def no_portal(
    monkeypatch: pytest.MonkeyPatch, restored_sites_file: None
) -> Iterator[None]:
    del restored_sites_file
    monkeypatch.setenv("STRATEGIST_SITE", "plasmodb")
    use_sites_file(str(REPO_ROOT / "e2e-sites.yaml"))
    site_values._values.cache_clear()
    yield
    site_values._values.cache_clear()


@pytest.mark.usefixtures("no_portal")
def test_a_site_has_no_portal_organisms_where_no_portal_is_served() -> None:
    values = SiteValues.for_site("plasmodb")

    assert (values.site_id, values.portal_organisms, values.is_portal) == (
        "plasmodb",
        (),
        False,
    )
    assert values.leaves != ()
