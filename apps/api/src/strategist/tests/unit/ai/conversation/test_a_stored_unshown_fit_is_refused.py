"""A stored column fit the site did not show, saved with no refusal status, is
refused when it loads, so its verdict never reads as a count of none."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from strategist.domain.column_fit import UNREADABLE_COLUMN_FIT, ColumnFit
from strategist.tests._support.column_fits import tm_fit


def test_a_stored_fit_with_no_refusal_status_is_refused_by_type() -> None:
    stored = tm_fit(0, 0).model_dump(by_alias=True, mode="json")
    del stored["refusedStatus"]
    stored["shown"] = False

    with pytest.raises(ValidationError) as refused:
        ColumnFit.model_validate(stored)

    assert [e["type"] for e in refused.value.errors()] == [UNREADABLE_COLUMN_FIT]


def test_a_stored_refusal_reloads_with_its_status() -> None:
    fit = tm_fit(0, 0).model_copy(update={"refused_status": 400})

    back = ColumnFit.model_validate(fit.model_dump(by_alias=True, mode="json"))

    assert (back, back.fits) == (fit, "not_shown")
