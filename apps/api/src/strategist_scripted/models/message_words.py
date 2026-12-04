"""What an arc copies out of the researcher's own message: a name it gives and
the control lists it pastes. No word of it chooses a route."""

from __future__ import annotations

import re

from assistant_core.models.scripted import current_user_text

from strategist_scripted.models.directive import without_tokens

_CONTROLS = re.compile(r"^(Positive|Negative) controls:\s*(.+)$", re.MULTILINE)
_ID_SEPARATOR = re.compile(r"[\s,]+")


def message() -> str:
    """The turn's message, with its arc token taken out."""
    return without_tokens(current_user_text.get())
