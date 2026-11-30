"""A deployment that serves no portal gives each site the same arc values,
less the organisms only the portal holds."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from strategist.platform.stage_sites import qa_sites_file, use_sites_file
from strategist_scripted.models import site_values
from strategist_scripted.models.site_values import SiteValues


def _components_file(qa_file: Path, target: Path) -> Path:
    served = yaml.safe_load(qa_file.read_text())
    served["sites"] = {
        site: config
        for site, config in served["sites"].items()
        if not config["is_portal"]
    }
    served["default_site"] = "plasmodb"
    target.write_text(yaml.safe_dump(served))
    return target


def _values_under(sites_file: str) -> SiteValues:
    use_sites_file(sites_file)
    site_values._values.cache_clear()
    return SiteValues.for_site("plasmodb")


@pytest.mark.usefixtures("restored_sites_file")
def test_a_site_has_no_portal_organisms_where_no_portal_is_served(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("STRATEGIST_SITE", "plasmodb")
    with_portal = _values_under(str(qa_sites_file()))
    components = _components_file(qa_sites_file(), tmp_path / "components.yaml")
    without = _values_under(str(components))
    site_values._values.cache_clear()

    assert without == with_portal.model_copy(update={"portal_organisms": ()})
    assert with_portal.portal_organisms != without.portal_organisms
