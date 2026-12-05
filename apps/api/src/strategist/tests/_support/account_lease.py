from __future__ import annotations

import fcntl
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ACCOUNT_LOCK = "strategist-wdk-test-account.lock"
TURNSTILE_LOCK = "strategist-wdk-test-account.turnstile"
_LOCKS = Path(tempfile.gettempdir())


@contextmanager
def _held(path: Path, operation: int) -> Iterator[None]:
    with path.open("a") as handle:
        fcntl.flock(handle, operation)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextmanager
def the_account_shared(locks: Path = _LOCKS) -> Iterator[None]:
    with (locks / ACCOUNT_LOCK).open("a") as account:
        with _held(locks / TURNSTILE_LOCK, fcntl.LOCK_SH):
            fcntl.flock(account, fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(account, fcntl.LOCK_UN)


@contextmanager
def the_account_alone(locks: Path = _LOCKS) -> Iterator[None]:
    with (
        _held(locks / TURNSTILE_LOCK, fcntl.LOCK_EX),
        _held(locks / ACCOUNT_LOCK, fcntl.LOCK_EX),
    ):
        yield


__all__ = ["ACCOUNT_LOCK", "TURNSTILE_LOCK", "the_account_alone", "the_account_shared"]
