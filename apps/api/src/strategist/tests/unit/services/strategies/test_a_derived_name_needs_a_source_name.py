from __future__ import annotations

import pytest

from strategist.services.strategies.naming import name_after


@pytest.mark.parametrize(
    ("source", "form", "expected"),
    [
        ("Kinase hunt", "{} (branch)", "Kinase hunt (branch)"),
        ("Kinase hunt", "Copy of {}", "Copy of Kinase hunt"),
        ("", "{} (branch)", ""),
        ("", "Copy of {}", ""),
        ("{0} braces", "{} (copy)", "{0} braces (copy)"),
    ],
)
def test_a_derived_name_comes_only_from_a_source_name(
    source: str, form: str, expected: str
) -> None:
    assert name_after(source, form) == expected
