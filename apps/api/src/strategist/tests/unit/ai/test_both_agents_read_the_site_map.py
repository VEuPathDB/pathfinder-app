from __future__ import annotations

import pytest

from strategist.platform.stage_sites import qa_sites_file, sites_file_in_force
from strategist.services.site_map import site_map_lines
from strategist.tests._support.agent_texts import BUILT, static_texts


@pytest.mark.parametrize("role", ["single", "explore"])
def test_the_agent_reads_one_line_per_site(role: str) -> None:
    with sites_file_in_force(qa_sites_file()):
        text = "\n".join(static_texts(role, BUILT[role]()))
        lines = site_map_lines()

    assert text.count("## The sites") == 1
    assert [line for line in lines if f"- {line}\n" not in text] == []
    assert "\n- VEuPathDB (All organisms): " in text


@pytest.mark.parametrize("role", ["single", "explore"])
def test_no_text_the_agent_reads_says_portal(role: str) -> None:
    with sites_file_in_force(qa_sites_file()):
        text = "\n".join(static_texts(role, BUILT[role]()))

    assert "portal" not in text.lower()
