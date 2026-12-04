"""A column fit is the site's own column read over a whole step against the value
its criterion binds, and the sample caveat is worded from it alone."""

from __future__ import annotations

from strategist.domain.column_fit import ColumnFit

_REFUSED = (
    "the site refused the # TM Domains (tm_count) column (HTTP 400) for "
    "'two or more transmembrane domains'"
)


def _fit(
    fitting: int,
    total: int,
    *,
    at_most: int | None = None,
    refused: int | None = None,
    no_value: int = 0,
) -> ColumnFit:
    return ColumnFit(
        criterion_id="c_tm",
        criterion_text="two or more transmembrane domains",
        wdk_step_id=441031663,
        column="tm_count",
        display_name="# TM Domains",
        bound_value="2 to 99",
        counted_in="transcripts",
        total=total,
        fitting=fitting,
        fitting_at_most=fitting if at_most is None else at_most,
        no_value=no_value,
        refused_status=refused,
    )


def test_every_gene_in_the_bound_fits_all() -> None:
    fit = _fit(840, 840)

    assert (fit.fits, fit.sentence) == (
        "all",
        "840 of 840 transcripts fit # TM Domains (2 to 99)",
    )


def test_a_bin_across_a_bound_is_stated_as_a_range_of_counts() -> None:
    fit = _fit(476, 840, at_most=618)

    assert (fit.fits, fit.sentence) == (
        "some",
        "476 to 618 of 840 transcripts fit # TM Domains (2 to 99)",
    )


def test_no_gene_in_the_bound_fits_none() -> None:
    assert _fit(0, 840).fits == "none"


def test_a_column_the_site_refuses_is_not_shown() -> None:
    fit = _fit(0, 0, refused=400)

    assert (fit.fits, fit.shown, fit.sentence) == ("not_shown", False, _REFUSED)


def test_records_with_no_value_are_stated_beside_the_fit() -> None:
    fit = _fit(740, 840, no_value=100)

    assert (fit.fits, fit.holds_no_value, fit.sentence) == (
        "some",
        False,
        "740 of 840 transcripts fit # TM Domains (2 to 99); 100 hold no value",
    )


def test_a_column_no_record_holds_a_value_of_is_stated_so() -> None:
    fit = _fit(0, 840, no_value=840)

    assert (fit.fits, fit.holds_no_value, fit.sentence) == (
        "none",
        True,
        "0 of 840 transcripts fit # TM Domains (2 to 99); 840 hold no value",
    )


def test_a_fit_and_its_records_with_no_value_fit_inside_the_step() -> None:
    assert _fit(800, 840, no_value=100).nesting_problem == (
        "a column fit holds fitting_at_most + no_value <= total"
    )


def test_the_counts_cannot_exceed_each_other() -> None:
    assert _fit(10, 8).nesting_problem == (
        "a column fit holds fitting <= fitting_at_most <= total"
    )


def test_a_refused_column_carries_no_count() -> None:
    assert _fit(3, 8, refused=400).nesting_problem == (
        "a column the site refused carries no count"
    )
