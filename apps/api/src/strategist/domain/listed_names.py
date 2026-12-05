from __future__ import annotations

from collections.abc import Sequence


def joined(names: Sequence[str], conjunction: str = "and") -> str:
    """The names as a sentence lists them: "A", "A and B", "A, B and C"."""
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} {conjunction} {names[-1]}"
