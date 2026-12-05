from __future__ import annotations

import fcntl
from pathlib import Path

from strategist.tests._support.account_lease import (
    ACCOUNT_LOCK,
    TURNSTILE_LOCK,
    the_account_alone,
    the_account_shared,
)


def _taken(path: Path, operation: int) -> bool:
    with path.open("a") as probe:
        try:
            fcntl.flock(probe, operation | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(probe, fcntl.LOCK_UN)
        return True


def test_a_shared_holder_keeps_the_account_from_one_that_needs_it_alone(
    tmp_path: Path,
) -> None:
    with the_account_shared(tmp_path):
        held = (
            _taken(tmp_path / ACCOUNT_LOCK, fcntl.LOCK_EX),
            _taken(tmp_path / ACCOUNT_LOCK, fcntl.LOCK_SH),
            _taken(tmp_path / TURNSTILE_LOCK, fcntl.LOCK_EX),
        )

    assert held == (False, True, True)


def test_a_run_that_needs_the_account_alone_admits_no_other_holder(
    tmp_path: Path,
) -> None:
    with the_account_alone(tmp_path):
        held = (
            _taken(tmp_path / ACCOUNT_LOCK, fcntl.LOCK_SH),
            _taken(tmp_path / TURNSTILE_LOCK, fcntl.LOCK_SH),
        )

    assert held == (False, False)


def test_each_lease_gives_the_account_back(tmp_path: Path) -> None:
    with the_account_shared(tmp_path):
        pass
    after_shared = _taken(tmp_path / ACCOUNT_LOCK, fcntl.LOCK_EX)
    with the_account_alone(tmp_path):
        pass
    after_alone = _taken(tmp_path / ACCOUNT_LOCK, fcntl.LOCK_EX)

    assert (after_shared, after_alone) == (True, True)
