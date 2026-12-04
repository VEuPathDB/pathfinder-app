from __future__ import annotations


def nothing_to_undo_message() -> str:
    """The failure of an undo over a strategy already at its previous revision."""
    return (
        "Nothing to undo: the strategy is the one before the last change. Tell "
        "the researcher so, and change nothing."
    )


def unreadable_revision_message(reason: str) -> str:
    return (
        "Nothing was undone: the revision before the last change does not parse, "
        f"so the strategy cannot go back to it: {reason}"
    )
