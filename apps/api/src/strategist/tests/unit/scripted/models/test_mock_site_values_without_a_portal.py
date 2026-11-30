"""A deployment that serves no portal gives each site the same arc values,
less the organisms only the portal holds."""

from __future__ import annotations

import pytest

from strategist.platform.paths import REPO_ROOT
from strategist.platform.stage_sites import qa_sites_file, use_sites_file
from strategist_scripted.models import site_values
from strategist_scripted.models.site_values import SiteValues


def _values_under(sites_file: str) -> SiteValues:
    use_sites_file(sites_file)
    site_values._values.cache_clear()
    return SiteValues.for_site("plasmodb")


@pytest.mark.usefixtures("restored_sites_file")
def test_a_site_has_no_portal_organisms_where_no_portal_is_served(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STRATEGIST_SITE", "plasmodb")
    with_portal = _values_under(str(qa_sites_file()))
    without = _values_under(str(REPO_ROOT / "e2e-sites.yaml"))
    site_values._values.cache_clear()

    assert without == with_portal.model_copy(update={"portal_organisms": ()})
    assert with_portal.portal_organisms != without.portal_organisms
